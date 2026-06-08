"""Section 1 — Cycle Overview.
Shows aggregate stats + horizontal color-coded cycle history bars.
"""

from __future__ import annotations
from datetime import datetime, date
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color

from ..models import Cycle
from ..orientation import OrientationResult
from ..chart import _compute_effective_fertility
from ..constants import (
    A4_PORTRAIT, A4_LANDSCAPE,
    MARGIN, CONTENT_W_PORTRAIT, CONTENT_W_LANDSCAPE,
    FONT_BOLD, FONT_REGULAR,
    PORTRAIT,
)

SECTION_NAME = "Cycle overview"

# ─── Colors ──────────────────────────────────────────────────────────────────
_C_PERIOD    = Color(0.941, 0.420, 0.435)
_C_LOW       = Color(0.922, 0.922, 0.922)
_C_HIGH      = Color(0.043, 0.737, 0.502)
_C_PEAK      = Color(0.569, 0.263, 0.851)
_C_OVU       = Color(0.094, 0.537, 0.737)
_C_PREG      = Color(0.800, 0.506, 0.773)
_C_BADGE     = Color(0.471, 0.090, 0.439)
_C_DARK_TEAL = Color(0.067, 0.176, 0.208)
_C_TEXT_DK   = Color(0.102, 0.102, 0.102)
_C_TEXT_GR   = Color(0.420, 0.420, 0.420)
_C_WHITE     = Color(1, 1, 1)
_C_BG        = Color(0.980, 0.980, 0.980)

_FERT_COLOR = {
    "low":       _C_LOW,
    "high":      _C_HIGH,
    "peak":      _C_PEAK,
    "ovulation": _C_OVU,
    "pdg_rise":  _C_OVU,
    "pregnancy": _C_PREG,
}

_LEGEND_ITEMS_BASE = [
    ("Period",              _C_PERIOD),
    ("Low Fertility",       _C_LOW),
    ("High Fertility",      _C_HIGH),
    ("Peak Fertility",      _C_PEAK),
    ("Ovulation Confirmed", _C_OVU),
]
_LEGEND_PREGNANCY = ("Pregnancy", _C_PREG)

# ─── Bar dimensions ───────────────────────────────────────────────────────────
_BAR_W_NORMAL = 6.0   # thin bars  (all cycles < 100 CDs)
_BAR_W_LONG   = 9.0   # thick bars (any cycle >= 100 CDs)
_BAR_GAP      = 2.0
_BAR_H        = 24.0


# ─── Layout constants ─────────────────────────────────────────────────────────
_CARD_TOP_TO_LEGEND = 30.0
_LEGEND_H           = 13.0
_LABEL_TO_BAR_GAP   = 7.0
_BAR_TO_CD_GAP      = 3.0
_CD_LABEL_H         = 6.0
_INTER_ROW_GAP      = 25.0   # gap between separate cycle entries
_SUB_ROW_GAP        = 10.0   # gap between wrapped sub-rows of the same cycle
_LABEL_H            = 11.0

# Page row limits (each visual sub-row counts as 1)
# First page has less space (stat cards + legend push bars down)
# Continuation pages start near the top so fit one extra row
_MAX_ROWS_PORTRAIT_FIRST  = 7
_MAX_ROWS_PORTRAIT_CONT   = 8
_MAX_ROWS_LANDSCAPE_FIRST = 4
_MAX_ROWS_LANDSCAPE_CONT  = 5


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _short_date(date_str: str, show_year: bool = False) -> str:
    try:
        fmt = "%b %-d, %Y" if show_year else "%b %-d"
        return datetime.strptime(date_str, "%Y-%m-%d").strftime(fmt)
    except Exception:
        return date_str


def _fmt_date(date_str: str) -> str:
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%b %-d, %Y")
    except Exception:
        return date_str


def _today_str() -> str:
    return date.today().strftime("%b %-d, %Y")


def _get_period_cds(cycle: Cycle) -> set[int]:
    """Return all CDs that are period days, from either symptom_logs or hormone_readings."""
    from_flow = {s.cycle_day for s in cycle.symptom_logs
                 if s.flow and s.flow not in (None, "none")}
    from_fert = {r.cycle_day for r in cycle.hormone_readings if r.fertility == "period"}
    return from_flow | from_fert


def _bar_color(cycle: Cycle, cd: int, eff_fert: dict | None = None) -> Color:
    # The +1 bar (one past confirmed CD) is always pink
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd and cd > cycle.pregnancy_confirmed_cd:
        return _C_PREG
    if cd in _get_period_cds(cycle):
        return _C_PERIOD
    # Use the effective fertility (8-day HF propagation) when available
    if eff_fert is not None:
        fert = eff_fert.get(cd)
    else:
        fert = {r.cycle_day: r.fertility for r in cycle.hormone_readings}.get(cd)
    if fert and fert not in ("pregnancy", "period") and fert in _FERT_COLOR:
        return _FERT_COLOR[fert]
    return _C_LOW


def _colored_cds(cycle: Cycle) -> set[int]:
    result: set[int] = set()
    for r in cycle.hormone_readings:
        if r.fertility and r.fertility not in ("low",):
            result.add(r.cycle_day)
    return result


def _compute_averages(cycles: list[Cycle]) -> tuple[int, int]:
    total_c, n_c = 0, 0
    total_p, n_p = 0, 0
    for cy in cycles:
        eff = (cy.pregnancy_confirmed_cd
               if (cy.is_pregnancy and cy.pregnancy_confirmed_cd)
               else cy.cycle_length)
        total_c += eff
        n_c += 1
        period_days = len(_get_period_cds(cy))
        if period_days:
            total_p += period_days
            n_p += 1
    return (round(total_c / n_c) if n_c else 0,
            round(total_p / n_p) if n_p else 0)


def _find_gaps(cycle: Cycle, max_cd: int | None = None,
               treat_low_as_gap: bool = False) -> list[tuple[int, int]]:
    """Return list of (gap_start_cd, gap_end_cd) for runs of >=28 CDs with no hormone tests.

    max_cd caps the scan so pregnancy cycles don't flag post-confirmation days as gaps.
    If treat_low_as_gap, days with only a 'low' fertility reading also count as untested.
    """
    # Period days always break a gap regardless of mode — they have real data to show
    period_cds = _get_period_cds(cycle)
    if treat_low_as_gap:
        tested = {r.cycle_day for r in cycle.hormone_readings
                  if r.fertility and r.fertility != "low"}
    else:
        tested = {r.cycle_day for r in cycle.hormone_readings}
    tested |= period_cds
    end = min(max_cd, cycle.cycle_length) if max_cd is not None else cycle.cycle_length
    gaps: list[tuple[int, int]] = []
    run_start: int | None = None
    run_len = 0
    for cd in range(1, end + 1):
        if cd not in tested:
            if run_start is None:
                run_start = cd
            run_len += 1
        else:
            if run_start is not None and run_len >= 28:
                gaps.append((run_start, cd - 1))
            run_start = None
            run_len = 0
    if run_start is not None and run_len >= 28:
        gaps.append((run_start, end))
    return gaps


def _build_segments(cycle: Cycle, is_current_pregnancy: bool,
                    treat_low_as_gap: bool = False) -> list:
    """
    Break a cycle into renderable segments, respecting:
    - Pregnancy clip (stop bars at confirmed_cd + 1 pink bar)
    - Gap collapse (>=28 untested CDs → gap marker)

    Returns list of items, each one of:
      ("bars",  [cd, ...])          — draw these CDs as colored bars
      ("gap",   n_days)             — draw a gap badge "· Nd gap ·"
      ("preg_badge", n_days, is_current)  — pregnancy end badge
    """
    # Determine effective end CD
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd:
        effective_end = cycle.pregnancy_confirmed_cd + 1  # +1 for the pink bar
    else:
        effective_end = cycle.cycle_length

    gaps = _find_gaps(cycle, max_cd=effective_end, treat_low_as_gap=treat_low_as_gap)
    gap_set: dict[int, int] = {}  # start_cd → end_cd
    for gs, ge in gaps:
        for cd in range(gs, ge + 1):
            gap_set[cd] = (gs, ge)

    segments: list = []
    current_bars: list[int] = []
    cd = 1
    in_gap: tuple | None = None

    while cd <= effective_end:
        if cd in gap_set:
            gs, ge = gap_set[cd]
            # flush current bars first
            if current_bars:
                segments.append(("bars", current_bars))
                current_bars = []
            gap_days = ge - gs + 1
            segments.append(("gap", gap_days))
            cd = ge + 1
        else:
            current_bars.append(cd)
            cd += 1

    if current_bars:
        segments.append(("bars", current_bars))

    # If the cycle ends with a gap, trim the last gap by 1 day and expose
    # the final CD as a visible low-fertility bar.
    if segments and segments[-1][0] == "gap":
        gap_days = segments[-1][1]
        if gap_days > 1:
            segments[-1] = ("gap", gap_days - 1)
        else:
            segments.pop()
        segments.append(("bars", [effective_end]))

    # Append pregnancy badge at the end
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd:
        preg_days = cycle.cycle_length - cycle.pregnancy_confirmed_cd
        segments.append(("preg_badge", preg_days, is_current_pregnancy))

    return segments


# ─── Drawing helpers ──────────────────────────────────────────────────────────

def _draw_stat_card(c: rl_canvas.Canvas, x: float, y_bot: float,
                    card_w: float, card_h: float,
                    label: str, value: int) -> None:
    c.setFillColor(_C_WHITE)
    c.rect(x, y_bot, card_w, card_h, fill=1, stroke=0)
    # c.setStrokeColor(Color(0.1, 0.1, 0.1))
    # c.setLineWidth(0.5)
    # c.rect(x, y_bot, card_w, card_h, fill=1, stroke=1)
    y_text = y_bot + 14
    c.setFont(FONT_REGULAR, 11)
    c.setFillColor(_C_TEXT_DK)
    c.drawString(x + 16, y_text, label)
    c.setFont(FONT_BOLD, 22)
    num_str = str(value)
    num_w = c.stringWidth(num_str, FONT_BOLD, 22)
    d_w   = c.stringWidth("d", FONT_REGULAR, 12)
    x_val = x + card_w - 10 - num_w - d_w
    c.setFillColor(_C_TEXT_DK)
    c.drawString(x_val, y_text, num_str)
    c.setFont(FONT_REGULAR, 12)
    c.drawString(x_val + num_w, y_text, "d")


def _draw_legend(c: rl_canvas.Canvas, x_start: float, y_top: float,
                 has_pregnancy: bool, chip_font_size: float = 8.0) -> None:
    items = list(_LEGEND_ITEMS_BASE)
    if has_pregnancy:
        items.append(_LEGEND_PREGNANCY)
    DOT_R  = 4.0
    DOT_D  = DOT_R * 2
    L_GAP  = 5.0
    I_GAP  = 16.0
    T_OFF  = -2.5
    dot_cy = y_top + DOT_R
    x = x_start
    c.setFont(FONT_REGULAR, chip_font_size)
    for label, color in items:
        c.setFillColor(color)
        c.circle(x + DOT_R, dot_cy, DOT_R, fill=1, stroke=0)
        c.setFillColor(_C_TEXT_DK)
        c.drawString(x + DOT_D + L_GAP, dot_cy + T_OFF, label)
        label_w = c.stringWidth(label, FONT_REGULAR, chip_font_size)
        x += DOT_D + L_GAP + label_w + I_GAP


def _draw_gap_badge(c: rl_canvas.Canvas, bx: float, bar_bot: float,
                    n_days: int) -> float:
    """Draw '· Nd gap ·' badge. Returns the width consumed."""
    text = f"· {n_days}d no tests ·"
    c.setFont(FONT_REGULAR, 8)
    c.setFillColor(_C_TEXT_DK)
    tw = c.stringWidth(text, FONT_REGULAR, 8)
    c.drawString(bx, bar_bot + _BAR_H / 2 - 3, text)
    return tw + 6


def _draw_preg_badge(c: rl_canvas.Canvas, bx: float, bar_bot: float,
                     n_days: int, is_current: bool) -> None:
    """Draw pregnancy annotation text after the last pregnancy bar."""
    if is_current:
        text = f"· {n_days}d pregnancy on {_today_str()} ·"
    else:
        text = f"· {n_days}d pregnancy ·"
    c.setFont(FONT_REGULAR, 8)
    c.setFillColor(_C_BADGE)
    c.drawString(bx, bar_bot + _BAR_H / 2 - 3, text)


def _row_height() -> float:
    """Height consumed by one visual sub-row (bars + CD labels)."""
    return _BAR_H + _BAR_TO_CD_GAP + _CD_LABEL_H


def _draw_cycle_row(
    c: rl_canvas.Canvas,
    cycle: Cycle,
    x_col: float,
    bar_top_rl: float,
    bar_w: float,
    bar_step: float,
    max_bars_per_row: int,
    is_current_pregnancy: bool,
    show_year: bool = False,
    treat_low_as_gap: bool = False,
) -> int:
    """
    Draw a complete cycle entry (label + all sub-rows of bars).
    Returns the number of visual sub-rows drawn (for page accounting).
    """
    full_rmap = {r.cycle_day: r for r in cycle.hormone_readings}
    eff_fert  = _compute_effective_fertility(
        full_rmap, cycle.cycle_length, cycle.is_pregnancy, cycle.pregnancy_confirmed_cd
    )
    segments = _build_segments(cycle, is_current_pregnancy, treat_low_as_gap=treat_low_as_gap)

    # Period boundary CDs: first and last of each contiguous period run
    flow_cds: set[int] = _get_period_cds(cycle)
    period_boundary_cds: set[int] = set()
    if flow_cds:
        sorted_flow = sorted(flow_cds)
        run_start = sorted_flow[0]
        prev = sorted_flow[0]
        for fcd in sorted_flow[1:]:
            if fcd != prev + 1:
                period_boundary_cds.add(run_start)
                period_boundary_cds.add(prev)
                run_start = fcd
            prev = fcd
        period_boundary_cds.add(run_start)
        period_boundary_cds.add(prev)

    # ── Cycle label (date range left-aligned; drawn now) ──────────────────────
    label_baseline = bar_top_rl + _LABEL_TO_BAR_GAP
    date_part  = f"{_short_date(cycle.start_date, show_year)} – {_short_date(cycle.end_date, show_year)}"
    extra_part = f"{cycle.cycle_length} days"

    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(_C_TEXT_DK)
    c.drawString(x_col, label_baseline, date_part)

    # ── Render segments across sub-rows ───────────────────────────────────────
    sub_row = 0          # current sub-row index
    bars_in_row = 0      # bars placed on the current sub-row so far
    gap_x_offset = 0.0  # extra x consumed by gap badges on current sub-row
    # Track right edge of the last bar on sub-row 0 for label placement
    last_row0_bar_right: float = x_col

    def _bar_bot(sr: int) -> float:
        """ReportLab y-bottom of bars for sub-row sr."""
        return bar_top_rl - _BAR_H - sr * (_BAR_H + _SUB_ROW_GAP + _BAR_TO_CD_GAP + _CD_LABEL_H)

    def _cur_x() -> float:
        return x_col + bars_in_row * bar_step + gap_x_offset

    cd_labels: dict[int, tuple[float, float]] = {}  # cd → (x, bar_bot_y) for label drawing

    for seg in segments:

        if seg[0] == "bars":
            cds: list[int] = seg[1]
            for cd in cds:
                # Wrap to next sub-row if needed
                if bars_in_row >= max_bars_per_row:
                    sub_row += 1
                    bars_in_row = 0
                    gap_x_offset = 0.0

                bx    = x_col + bars_in_row * bar_step + gap_x_offset
                bb    = _bar_bot(sub_row)
                color = _bar_color(cycle, cd, eff_fert)
                c.setFillColor(color)
                c.rect(bx, bb, bar_w, _BAR_H, fill=1, stroke=0)

                if cd in flow_cds:
                    if cd in period_boundary_cds:
                        cd_labels[cd] = (bx, bb)
                elif eff_fert.get(cd) not in (None, "low"):
                    cd_labels[cd] = (bx, bb)

                bars_in_row += 1
                if sub_row == 0:
                    last_row0_bar_right = bx + bar_w

        elif seg[0] == "gap":
            n_days: int = seg[1]
            bx = _cur_x()
            bb = _bar_bot(sub_row)
            badge_w = _draw_gap_badge(c, bx, bb, n_days)
            # Advance offset so bars after gap don't overlap the badge text
            gap_x_offset += badge_w

        elif seg[0] == "preg_badge":
            n_days: int = seg[1]
            is_cur: bool = seg[2]
            bx = _cur_x()
            bb = _bar_bot(sub_row)
            _draw_preg_badge(c, bx, bb, n_days, is_cur)

    # ── "X days" label — right edge aligned to last bar on row 0 ─────────────
    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(_C_TEXT_DK)
    extra_w = c.stringWidth(extra_part, FONT_REGULAR, 9)
    c.drawString(last_row0_bar_right - extra_w, label_baseline, extra_part)

    # ── Draw CD number labels ─────────────────────────────────────────────────
    c.setFont(FONT_REGULAR, 5)
    c.setFillColor(_C_TEXT_DK)
    for cd, (bx, bb) in cd_labels.items():
        cd_y = bb - _BAR_TO_CD_GAP - _CD_LABEL_H + 2
        c.drawString(bx, cd_y, str(cd))

    total_sub_rows = sub_row + 1
    return total_sub_rows


# ─── Page renderer ────────────────────────────────────────────────────────────

def render_cycle_overview(
    c: rl_canvas.Canvas,
    cycles: list[Cycle],
    orientation: OrientationResult,
    page_tracker: "PageTracker",
    multi_year: bool = False,
    treat_low_as_gap: bool = False,
) -> None:
    from ..pdf_builder import PageTracker

    is_portrait = orientation.mode == PORTRAIT
    
    if is_portrait:
        page_w, page_h = A4_PORTRAIT
        content_w    = CONTENT_W_PORTRAIT
        content_top  = 66.0
        subtitle_font = 13
        stat_card_w  = 269.0
        stat_card_gap = 2.0
        stat_x_left  = MARGIN + 1
        stat_x_right = MARGIN + 1 + stat_card_w + stat_card_gap
        white_card_x = MARGIN + 1
        white_card_w = content_w - 2
        col_x_starts   = [MARGIN + 17]
        max_rows_first = _MAX_ROWS_PORTRAIT_FIRST
        max_rows_cont  = _MAX_ROWS_PORTRAIT_CONT
    else:
        page_w, page_h = A4_LANDSCAPE
        content_w    = CONTENT_W_LANDSCAPE
        content_top  = 58.0
        subtitle_font = 14
        stat_card_w  = 395.5
        stat_card_gap = 2.0
        stat_x_left  = MARGIN + 1
        stat_x_right = MARGIN + 1 + stat_card_w + stat_card_gap
        white_card_x = MARGIN + 1
        white_card_w = content_w + 1
        col_x_starts   = [MARGIN + 17]
        max_rows_first = _MAX_ROWS_LANDSCAPE_FIRST
        max_rows_cont  = _MAX_ROWS_LANDSCAPE_CONT

    stat_card_h = 38.0

    sorted_cycles = sorted(cycles, key=lambda cy: cy.start_date)
    has_pregnancy = any(cy.is_pregnancy for cy in sorted_cycles)
    avg_cycle, avg_period = _compute_averages(sorted_cycles)

    long_cycle_mode = any(cy.cycle_length > 100 for cy in sorted_cycles)
    bar_w    = _BAR_W_LONG  if long_cycle_mode else _BAR_W_NORMAL
    bar_step = bar_w + _BAR_GAP

    # Dynamically compute max bars per row from available column width
    col_usable_w   = content_w - (col_x_starts[0] - MARGIN)
    max_bars_per_row = int(col_usable_w / bar_step)
    # print(f"DEBUG: content_w={content_w}, col_x_starts[0]={col_x_starts[0]}, col_usable_w={col_usable_w}, max_bars_per_row={max_bars_per_row}")
    # The last cycle in sorted order is the "current" one for pregnancy badge wording
    last_cycle = sorted_cycles[-1] if sorted_cycles else None

    # ── First page header ─────────────────────────────────────────────────────
    page_tracker.new_page(c, orientation.mode, SECTION_NAME)

    y_content   = page_h - content_top
    y_subtitle  = y_content - (8 if is_portrait else 5)
    y_stat_bot  = page_h - 122.0

    # Page 1: card sits below stat cards
    y_hist_label_p1 = page_h - (144.0 if is_portrait else 147.0)
    y_card_top_p1   = page_h - (138.0 if is_portrait else 157.0)

    # Continuation pages: card starts near the top (just below section header)
    y_hist_label_cont = page_h - (content_top + 20.0)
    y_card_top_cont   = page_h - (content_top + 26.0)

    # Subtitle
    if sorted_cycles:
        date_range = (f"{_fmt_date(sorted_cycles[0].start_date)} – "
                      f"{_fmt_date(sorted_cycles[-1].end_date)}")
    else:
        date_range = ""

    c.setFont(FONT_REGULAR, subtitle_font)
    c.setFillColor(_C_TEXT_DK)
    cycles_txt = f"{len(cycles)} cycles"
    c.drawString(MARGIN + 1, y_subtitle, cycles_txt)
    sep_x = MARGIN + 1 + c.stringWidth(cycles_txt, FONT_REGULAR, subtitle_font) + 6
    c.setFillColor(_C_DARK_TEAL)
    c.circle(sep_x, y_subtitle + 3, 1.2, fill=1, stroke=0)
    c.setFont(FONT_REGULAR, subtitle_font)
    c.setFillColor(_C_TEXT_DK)
    c.drawString(sep_x + 5, y_subtitle, date_range)

    # Stat cards
    _draw_stat_card(c, stat_x_left,  y_stat_bot, stat_card_w, stat_card_h,
                    "Avg. cycle length",  avg_cycle)
    _draw_stat_card(c, stat_x_right, y_stat_bot, stat_card_w, stat_card_h,
                    "Avg. period length", avg_period)

    # ── Page content renderer ─────────────────────────────────────────────────
    def _start_page(is_first: bool) -> float:
        """Draw white card + Cycle history header + legend. Returns first_bar_top."""
        yct = y_card_top_p1 if is_first else y_card_top_cont
        yhl = y_hist_label_p1 if is_first else y_hist_label_cont
        # Extend card all the way down to just above the footer so every cycle
        # row sits on the white background regardless of how many cycles there are.
        footer_rl = page_h - (790.0 if is_portrait else 543.0)
        c.setFillColor(_C_WHITE)
        c.rect(white_card_x, footer_rl, white_card_w, yct - footer_rl, fill=1, stroke=0)
        c.setFont(FONT_BOLD, 11)
        c.setFillColor(_C_TEXT_DK)
        if is_first:
            c.drawString(MARGIN + 1, yhl, "Cycle history")
            legend_top_rl = yct - _CARD_TOP_TO_LEGEND
            _draw_legend(c, col_x_starts[0], legend_top_rl, has_pregnancy)
            # Page 1: first bar sits below legend (72pt from card top)
            return yct - 72.0
        else:
            # Continuation: no header — bars start with a small top margin
            return yct - 10.0

    def _row_top(row_index: int, first_bar_top: float) -> float:
        """RL y-top of bars for a given row_index (0-based) on the current page."""
        row_h = (_BAR_H + _LABEL_H + _LABEL_TO_BAR_GAP +
                 _BAR_TO_CD_GAP + _CD_LABEL_H + _INTER_ROW_GAP)
        return first_bar_top - row_index * row_h

    # ── Main rendering loop ───────────────────────────────────────────────────
    cur_first_bar_top = _start_page(is_first=True)
    page_row     = 0   # rows consumed on current page (each sub-row counts as 1)
    cur_max_rows = max_rows_first  # first page has less space; switch after first break

    for cycle in sorted_cycles:
        is_cur_preg = (cycle.is_pregnancy and cycle == last_cycle)

        # Estimate sub-rows this cycle will need
        segs = _build_segments(cycle, is_cur_preg, treat_low_as_gap=treat_low_as_gap)
        total_bars = sum(len(s[1]) for s in segs if s[0] == "bars")
        estimated_sub_rows = max(1, -(-total_bars // max_bars_per_row))  # ceil div

        # If it won't fit, start a new page
        if page_row + estimated_sub_rows > cur_max_rows:
            page_tracker.new_page(c, orientation.mode, SECTION_NAME)
            cur_first_bar_top = _start_page(is_first=False)
            page_row     = 0
            cur_max_rows = max_rows_cont  # continuation pages have more room

        x_col   = col_x_starts[0]
        row_pos = page_row

        bar_top = _row_top(row_pos, cur_first_bar_top)
        sub_rows_drawn = _draw_cycle_row(
            c, cycle, x_col, bar_top, bar_w, bar_step,
            max_bars_per_row, is_cur_preg,
            show_year=multi_year, treat_low_as_gap=treat_low_as_gap,
        )

        page_row += sub_rows_drawn