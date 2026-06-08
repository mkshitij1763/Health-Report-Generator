"""Section 3 — Daily Hormone Values.
Per-cycle: legend pills + hormone chart on top + daily values table below.

Demo layout (SVG y from top, portrait):
  y=66–85  : hormone legend pills (left) + line-color dots (right)
  y=90–308 : hormone chart (218 pt)
  y=310–760: table (header 30 pt + up to 20 rows × 21 pt)

Overflow pages: table header starts at y=66 immediately (no chart/pills).
"""
from __future__ import annotations
import io
from datetime import datetime, timedelta

from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader

from ..models import Cycle
from ..orientation import OrientationResult, get_dynamic_chunks, get_hormone_gaps
from ..chart import (render_hormone_chart, CHART_H as CHART_IMG_H,
                     CD_W, CD1_P, CD1_L,
                     _find_hormone_gaps, _build_compressed_layout)
from ..constants import (
    A4_PORTRAIT, A4_LANDSCAPE,
    MARGIN, CONTENT_W_PORTRAIT, CONTENT_W_LANDSCAPE,
    FONT_BOLD, FONT_REGULAR,
    TABLE_HEADER_H, TABLE_ROW_H,
    PORTRAIT, LANDSCAPE,
    HORMONE_COLORS,
)

SECTION_NAME = "Daily Hormone Values"

# ── Cycle-label appearance (the "Apr 2 – Apr 25" line above each chart) ───────
_CYCLE_LABEL_FS     = 9     # font size (pt)
_CYCLE_LABEL_OFFSET = 12    # pts below the content-top y where the baseline sits

# ── Legend pill colours (solid end of gradient, from SVG) ────────────────────
_PILL = {
    "bbt": (0xAB/255, 0x66/255, 0xA5/255),   # #AB66A5 pink/purple
    "pdg": (0x00/255, 0x9B/255, 0xAE/255),   # #009BAE blue-teal
    "lh":  (0x88/255, 0x28/255, 0xE2/255),   # #8828E2 purple
    "e3g": (0x10/255, 0x9E/255, 0x6F/255),   # #109E6F green
    "low": (0xEC/255, 0xEC/255, 0xEC/255),   # #ECECEC gray
}
_PILL_LABELS = ["BBT", "PdG", "LH", "E3G", "Low"]
_PILL_KEYS   = ["bbt", "pdg", "lh", "e3g", "low"]

# ── Legend dots (right side) — hormone line colors ───────────────────────────
_DOT_ITEMS = [
    ("PdG (ug/ml)",   HORMONE_COLORS["pdg"]),
    ("LH (mIU/ml)",   HORMONE_COLORS["lh"]),
    ("FSH (mIU/ml)",  HORMONE_COLORS["fsh"]),
    ("E3G (ng/ml)",   HORMONE_COLORS["e3g"]),
]

# ── Row background colours (from SVG analysis) ────────────────────────────────
_ROW_BG = {
    "low":       Color(1, 1, 1),                              # white
    "high":      Color(241/255, 251/255, 245/255),            # #F1FBF5
    "peak":      Color(250/255, 244/255, 255/255),            # #FAF4FF
    "ovulation": Color(238/255, 252/255, 255/255),            # #EEFCFF
    "pdg_rise":  Color(238/255, 252/255, 255/255),            # #EEFCFF
    "pregnancy": Color(242/255, 220/255, 240/255),            # #F2DCF0
}

# ── Table colours ─────────────────────────────────────────────────────────────
_TEXT    = Color(17/255,  45/255,  53/255)    # #112D35
_SEP     = Color(234/255, 236/255, 237/255)   # #EAECED
_BG_PAGE = Color(0.98, 0.98, 0.98)

# ── Column widths (portrait, sum=547 pt) ─────────────────────────────────────
_COLS_P = [37.0, 42.0, 64.0, 85.0, 75.0, 62.0, 60.0, 58.0, 64.0]
_HDRS   = ["CD", "Date", "Time\n(UTC)", "Fertility",
           "E3G\n(ng/ml)", "PdG\n(ug/ml)",
           "LH\n(mIU/ml)", "FSH\n(mIU/ml)", "BBT\n(°F)"]


_PREG_BADGE = Color(0.851, 0.420, 0.812)


def _c(rgb: tuple) -> Color:
    return Color(rgb[0], rgb[1], rgb[2])


def _today_str() -> str:
    from datetime import date
    return date.today().strftime("%b %-d, %Y")


def _draw_preg_badge(c, x: float, y_center: float, n_days: int, is_current: bool) -> None:
    """Pink pregnancy duration badge drawn over the chart."""
    text = (f"· {n_days}d pregnancy on {_today_str()} ·" if is_current
            else f"· {n_days}d pregnancy ·")
    c.setFont(FONT_BOLD, 7)
    tw = c.stringWidth(text, FONT_BOLD, 7)
    bw = tw + 14
    c.setFillColor(_PREG_BADGE)
    c.roundRect(x, y_center - 6, bw, 12, 3, fill=1, stroke=0)
    c.setFillColor(Color(1, 1, 1))
    c.drawString(x + 7, y_center - 3.5, text)


def _fmt_date(s: str, show_year: bool = False) -> str:
    try:
        fmt = "%b %-d, %Y" if show_year else "%b %-d"
        return datetime.strptime(s, "%Y-%m-%d").strftime(fmt)
    except Exception:
        return s


def _cd_date(cycle: Cycle, cd: int) -> str:
    try:
        start = datetime.strptime(cycle.start_date, "%Y-%m-%d")
        return (start + timedelta(days=cd - 1)).strftime("%b %d")
    except Exception:
        return "–"


def _fmt_val(v) -> str:
    if v is None:
        return "–"
    if isinstance(v, float):
        return f"{v:.1f}"
    return str(v)


def _embed_chart(c: rl_canvas.Canvas, png: bytes,
                 x: float, y: float, w: float, h: float) -> None:
    img = ImageReader(io.BytesIO(png))
    c.drawImage(img, x, y, width=w, height=h,
                preserveAspectRatio=False, mask="auto")


def _col_widths(content_w: float) -> list[float]:
    """Scale portrait column widths to actual content_w."""
    portrait_total = sum(_COLS_P)
    scale = content_w / portrait_total
    return [w * scale for w in _COLS_P]


# ── Legend row ────────────────────────────────────────────────────────────────

def _draw_legend(c: rl_canvas.Canvas, x: float, y_top_rl: float,
                 content_w: float, has_pregnancy: bool = False) -> None:
    """Fertility chips (left) + hormone dots (right) — same style as Section 2."""
    chip_h   = 10.0
    chip_r   = 2.5
    chip_gap = 5.0
    item_gap = 8.0
    fs       = 7.0
    chip_y   = y_top_rl - chip_h   # RL y of chip bottom

    _C_LOW  = (0.878, 0.878, 0.878)
    _C_HIGH = (0.043, 0.737, 0.502)
    _C_PEAK = (0.533, 0.157, 0.886)
    _C_PDG  = (0.094, 0.537, 0.737)
    _C_PREG = (0.800, 0.506, 0.773)

    fertility_items = [
        ("High fertility", _C_HIGH),
        ("Peak fertility", _C_PEAK),
        ("Ovulation Confirmed", _C_PDG),
    ]
    if has_pregnancy:
        fertility_items.append(("Pregnancy", _C_PREG))

    cx = x
    for label, rgb in fertility_items:
        c.setFillColor(_c(rgb))
        c.roundRect(cx, chip_y, chip_h, chip_h, chip_r, fill=1, stroke=0)
        c.setFont(FONT_REGULAR, fs)
        c.setFillColor(_TEXT)
        c.drawString(cx + chip_h + chip_gap, chip_y + 2, label)
        cx += chip_h + chip_gap + c.stringWidth(label, FONT_REGULAR, fs) + item_gap

    # Right-side hormone dots
    dot_r   = 3.5
    dot_gap = 5.0
    dot_items_w = sum(
        dot_r * 2 + dot_gap + c.stringWidth(lbl, FONT_REGULAR, fs) + item_gap
        for lbl, _ in _DOT_ITEMS
    )
    hx = x + content_w - dot_items_w
    dot_cy = chip_y + chip_h / 2
    for label, rgb in _DOT_ITEMS:
        c.setFillColor(_c(rgb))
        c.circle(hx + dot_r, dot_cy, dot_r, fill=1, stroke=0)
        c.setFont(FONT_REGULAR, fs)
        c.setFillColor(_TEXT)
        c.drawString(hx + dot_r * 2 + dot_gap, chip_y + 2, label)
        hx += dot_r * 2 + dot_gap + c.stringWidth(label, FONT_REGULAR, fs) + item_gap


# ── Table drawing ─────────────────────────────────────────────────────────────

def _draw_table_header(c: rl_canvas.Canvas, x: float, y_top_rl: float,
                       col_widths: list[float]) -> None:
    """Draw the 30 pt column header row (white bg, bold text, bottom separator)."""
    h = TABLE_HEADER_H   # 30 pt
    total_w = sum(col_widths)

    # White background (matches table container)
    c.setFillColor(Color(1, 1, 1))
    c.rect(x, y_top_rl - h, total_w, h, fill=1, stroke=0)

    # Bottom separator
    c.setFillColor(_SEP)
    c.rect(x, y_top_rl - h, total_w, 0.4, fill=1, stroke=0)

    # Column header text (two-line for units)
    cx = x
    for hdr, cw in zip(_HDRS, col_widths):
        lines = hdr.split("\n")
        c.setFont(FONT_BOLD, 7)
        c.setFillColor(_TEXT)
        if len(lines) == 2:
            c.drawString(cx + 4, y_top_rl - 13, lines[0])
            c.drawString(cx + 4, y_top_rl - 22, lines[1])
        else:
            c.drawString(cx + 4, y_top_rl - h / 2 - 3, lines[0])
        cx += cw


def _draw_row(c: rl_canvas.Canvas, x: float, y_top_rl: float,
              col_widths: list[float], row_data: list[str],
              fertility: str, is_no_reading: bool) -> None:
    """Draw one 21 pt data row with fertility background + bottom separator."""
    h = TABLE_ROW_H   # 21 pt
    total_w = sum(col_widths)

    bg = _ROW_BG.get(fertility, Color(1, 1, 1))
    c.setFillColor(bg)
    c.rect(x, y_top_rl - h, total_w, h, fill=1, stroke=0)

    # Bottom separator
    c.setFillColor(_SEP)
    c.rect(x, y_top_rl - h, total_w, 0.4, fill=1, stroke=0)

    # Cell text
    cx = x
    for val, cw in zip(row_data, col_widths):
        text_color = Color(0.65, 0.65, 0.65) if is_no_reading and val == "–" else _TEXT
        c.setFont(FONT_REGULAR, 7)
        c.setFillColor(text_color)
        c.drawString(cx + 4, y_top_rl - h / 2 - 2.5, val)
        cx += cw


# ── Per-cycle renderer ────────────────────────────────────────────────────────

def _render_cycle(
    c: rl_canvas.Canvas,
    cycle: Cycle,
    orientation: OrientationResult,
    page_tracker,
    content_w: float,
    page_h: float,
    content_top_from_top: float,
    footer_from_top: float,
    is_cur_preg: bool = False,
    is_current_cycle: bool = False,
    show_year: bool = False,
) -> None:
    axis_cds     = orientation.axis_cds
    footer_rl    = page_h - footer_from_top
    content_rl   = page_h - content_top_from_top   # RL y of content top

    # Gaps from SVG measurements
    LEGEND_H = 14.0     # chip row height (10pt chip + 4pt breathing room)
    LEGEND_GAP = 5.0    # gap between pills and chart
    CHART_GAP = 2.0     # gap between chart and table
    TABLE_RX = 8.0      # rounded corner radius for table container

    if orientation.mode == LANDSCAPE:
        chart_chunks = get_dynamic_chunks(cycle)
    else:
        chart_chunks = [(1, cycle.cycle_length)]

    # Clip pregnancy cycles: show up to the last hormone test in the pregnancy zone
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd:
        last_preg_test = max(
            (r.cycle_day for r in cycle.hormone_readings
             if r.cycle_day > cycle.pregnancy_confirmed_cd and r.has_hormone_data()),
            default=0,
        )
        preg_end = max(last_preg_test, cycle.pregnancy_confirmed_cd + 2)
        chart_chunks = [
            (cs, min(ce, preg_end))
            for cs, ce in chart_chunks
            if cs <= preg_end
        ]

    # Build gap set
    gap_cds: set[int] = set()
    for gs, gl in get_hormone_gaps(cycle):
        for cd in range(gs, gs + gl):
            gap_cds.add(cd)

    # ── First page of this cycle ─────────────────────────────────────────────
    page_tracker.new_page(c, orientation.mode, SECTION_NAME)
    y = content_rl   # current RL y (top of available area)

    # Legend chips
    _draw_legend(c, MARGIN, y, content_w, has_pregnancy=cycle.is_pregnancy)
    y -= LEGEND_H + LEGEND_GAP

    # Cycle label (matching Sections 2 & 3 style)
    s_date = _fmt_date(cycle.start_date, show_year)
    e_date = _fmt_date(cycle.end_date, show_year)
    label = f"Cycle  {s_date} – {e_date}"
    if is_current_cycle:
        label += "  ·  Ongoing Cycle"
    days_str = "" if is_current_cycle else f"{cycle.cycle_length} days"
    c.setFont(FONT_BOLD, _CYCLE_LABEL_FS)
    c.setFillColor(Color(0.07, 0.18, 0.21))
    c.drawString(MARGIN, y - _CYCLE_LABEL_OFFSET, label)
    c.setFont(FONT_REGULAR, _CYCLE_LABEL_FS)
    days_w = c.stringWidth(days_str, FONT_REGULAR, _CYCLE_LABEL_FS)
    c.drawString(MARGIN + content_w - days_w, y - _CYCLE_LABEL_OFFSET, days_str)
    y -= 14

    # Chart chunk(s)
    last_chart_bot: float | None = None
    last_chart_cs = last_chart_ce = 1
    for chunk_idx, (cs, ce) in enumerate(chart_chunks):
        if chunk_idx > 0:
            if y - CHART_IMG_H < footer_rl + 10:
                page_tracker.new_page(c, orientation.mode, SECTION_NAME)
                y = content_rl
            cl = f"CD{cs}–CD{ce}  · continued"
            c.setFont(FONT_REGULAR, 6)
            c.setFillColor(Color(0.45, 0.45, 0.45))
            c.drawString(MARGIN, y - 9, cl)
            y -= 12

        png = render_hormone_chart(
            cycle=cycle, start_cd=cs, end_cd=ce,
            axis_cds=axis_cds, fig_width_pt=content_w,
            is_pregnancy=cycle.is_pregnancy,
            compress_gaps=True, gap_pill_width=50.0,
        )
        chart_bot = y - CHART_IMG_H
        _embed_chart(c, png, MARGIN, chart_bot, content_w, CHART_IMG_H)
        last_chart_bot = chart_bot
        last_chart_cs, last_chart_ce = cs, ce
        y -= CHART_IMG_H + CHART_GAP

    # Pregnancy badge drawn over the last chart chunk
    if (cycle.is_pregnancy and cycle.pregnancy_confirmed_cd
            and chart_chunks and last_chart_bot is not None):
        preg_days = cycle.cycle_length - last_chart_ce
        if preg_days > 0:
            cd1_x = CD1_P if axis_cds <= 33 else CD1_L
            full_rmap = {r.cycle_day: r for r in cycle.hormone_readings}
            _period_cds = ({s.cycle_day for s in cycle.symptom_logs
                            if s.flow and s.flow not in (None, "none")} |
                           {r.cycle_day for r in cycle.hormone_readings if r.fertility == "period"})
            gap_rngs = _find_hormone_gaps(full_rmap, last_chart_cs, last_chart_ce,
                                          period_cds=_period_cds)
            if gap_rngs:
                cd_to_cx, _, cdw_eff = _build_compressed_layout(
                    gap_rngs, last_chart_cs, last_chart_ce,
                    content_w, cd1_x, 50.0, cdw_override=CD_W
                )
                badge_chart_x = next(
                    (cd_to_cx[cd] + cdw_eff / 2
                     for cd in range(last_chart_ce, last_chart_cs - 1, -1)
                     if cd in cd_to_cx),
                    cd1_x + (last_chart_ce - last_chart_cs + 1) * CD_W,
                )
            else:
                badge_chart_x = cd1_x + (last_chart_ce - last_chart_cs + 1) * CD_W
            badge_y = last_chart_bot + CHART_IMG_H / 2
            _draw_preg_badge(c, MARGIN + badge_chart_x, badge_y, preg_days, is_cur_preg)

    # ── Build rows ───────────────────────────────────────────────────────────
    readings_by_cd = {r.cycle_day: r for r in cycle.hormone_readings}
    col_widths = _col_widths(content_w)
    rows = []
    for cd in range(1, cycle.cycle_length + 1):
        if cd in gap_cds:
            continue
        r = readings_by_cd.get(cd)
        # Skip rows where the user neither took a test nor logged BBT
        if r is None or (
            r.e3g is None and r.pdg is None and r.lh is None
            and r.fsh is None and r.bbt is None
        ):
            continue
        fertility = (r.fertility or "low") if r else "low"
        if (cycle.is_pregnancy and cycle.pregnancy_confirmed_cd
                and cd >= cycle.pregnancy_confirmed_cd):
            fertility = "pregnancy"
        _FERT_LABELS = {
            "ovulation": "Ovulation Confirmed",
            "pdg_rise":  "Ovulation Confirmed",
            "pregnancy": "Pregnant",
        }
        fert_label = _FERT_LABELS.get(fertility, fertility.replace("_", " ").title()) if r else "–"
        rows.append({
            "cd": str(cd),
            "date": _fmt_date(r.date) if r else _cd_date(cycle, cd),
            "time": (r.time or "–") if r else "–",
            "fertility": fert_label,
            "e3g": _fmt_val(r.e3g if r else None),
            "pdg": _fmt_val(r.pdg if r else None),
            "lh": _fmt_val(r.lh if r else None),
            "fsh": _fmt_val(r.fsh if r else None),
            "bbt": _fmt_val(r.bbt if r else None),
            "_fkey": fertility,
            "_no_reading": r is None,
        })

    # ── Draw table ───────────────────────────────────────────────────────────
    total_w = sum(col_widths)

    def _card_border(top_rl: float, bot_rl: float, rx: float = TABLE_RX) -> None:
        h = top_rl - bot_rl
        if h > 0:
            c.setStrokeColor(Color(0.88, 0.88, 0.88))
            c.setLineWidth(0.5)
            c.roundRect(MARGIN, bot_rl, total_w, h, rx, fill=0, stroke=1)

    table_top_rl = y   # RL y of the table header top on this page
    on_first_table_page = True

    _draw_table_header(c, MARGIN, y, col_widths)
    y -= TABLE_HEADER_H

    for row in rows:
        if y - TABLE_ROW_H < footer_rl + 6:
            # Close card on this page, start overflow page
            _card_border(table_top_rl, y)
            page_tracker.new_page(c, orientation.mode, SECTION_NAME)
            y = content_rl
            on_first_table_page = False
            table_top_rl = y
            _draw_table_header(c, MARGIN, y, col_widths)
            y -= TABLE_HEADER_H

        row_data = [row["cd"], row["date"], row["time"], row["fertility"],
                    row["e3g"], row["pdg"], row["lh"], row["fsh"], row["bbt"]]
        _draw_row(c, MARGIN, y, col_widths, row_data,
                  row["_fkey"], row["_no_reading"])
        y -= TABLE_ROW_H

    # Close card border on the last page
    _card_border(table_top_rl, y)


# ── Public entry point ────────────────────────────────────────────────────────

def render_hormone_values(
    c: rl_canvas.Canvas,
    cycles: list[Cycle],
    orientation: OrientationResult,
    page_tracker,
    multi_year: bool = False,
) -> None:
    sorted_cycles = sorted(cycles, key=lambda cy: cy.start_date)

    if orientation.mode == PORTRAIT:
        page_h = A4_PORTRAIT[1]
        content_w = CONTENT_W_PORTRAIT
        content_top = 66.0
        footer_from_top = 790.0
    else:
        page_h = A4_LANDSCAPE[1]
        content_w = CONTENT_W_LANDSCAPE
        content_top = 58.0
        footer_from_top = 543.0

    last_cycle = sorted_cycles[-1] if sorted_cycles else None
    for cycle in sorted_cycles:
        is_current = (cycle == last_cycle)
        is_cur_preg = (cycle.is_pregnancy and is_current)
        _render_cycle(
            c, cycle, orientation, page_tracker,
            content_w, page_h, content_top, footer_from_top,
            is_cur_preg=is_cur_preg, is_current_cycle=is_current, show_year=multi_year,
        )
