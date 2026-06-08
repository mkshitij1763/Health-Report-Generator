"""Section 2 — Cycles Comparison."""
from __future__ import annotations
import io
from datetime import datetime, date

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
    HORMONE_COLORS,
    PORTRAIT, LANDSCAPE,
)

SECTION_NAME = "Cycles Comparison"

# ── Layout constants ──────────────────────────────────────────────────────────
_CYCLE_LABEL_FS = 10     # font size for the "Apr 2 – Apr 25" date label above each chart
_LABEL_H       = 13.0   # strip height above chart image; label sits at (y_top - _LABEL_H + 3)
_CHART_GAP     = 6.0    # vertical gap between chart blocks
_LEGEND_H      = 22.0   # legend row height (only on first page)
_GAP_BADGE_H   = 14.0   # height consumed by an inline gap badge row
_PREG_TAIL_CDS = 2      # CDs to show after pregnancy_confirmed_cd before badge

# ── Colors ────────────────────────────────────────────────────────────────────
_C_LOW       = (0.878, 0.878, 0.878)
_C_HIGH      = (0.043, 0.737, 0.502)
_C_PEAK      = (0.533, 0.157, 0.886)
_C_PDG       = (0.094, 0.537, 0.737)
_C_PREG      = (0.800, 0.506, 0.773)
_C_DARK_TEAL = Color(0.067, 0.176, 0.208)
_PREG_BADGE  = Color(0.851, 0.420, 0.812)
_C_TEXT      = Color(0.07, 0.18, 0.21)


def _c(rgb: tuple) -> Color:
    return Color(rgb[0], rgb[1], rgb[2])


def _fmt_date(s: str, show_year: bool = False) -> str:
    try:
        fmt = "%b %-d, %Y" if show_year else "%b %-d"
        return datetime.strptime(s, "%Y-%m-%d").strftime(fmt)
    except Exception:
        return s


def _today_str() -> str:
    return date.today().strftime("%b %-d, %Y")


# ── Legend ────────────────────────────────────────────────────────────────────

def _draw_legend(c: rl_canvas.Canvas, x: float, y: float,
                 content_w: float, has_pregnancy: bool) -> None:
    """Fertility chips (left side only)."""
    chip_h   = 10.0
    chip_r   = 2.5
    chip_gap = 5.0
    item_gap = 8.0
    fs       = 7.0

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
        c.roundRect(cx, y, chip_h, chip_h, chip_r, fill=1, stroke=0)
        c.setFont(FONT_REGULAR, fs)
        c.setFillColor(_C_TEXT)
        c.drawString(cx + chip_h + chip_gap, y + 2, label)
        cx += chip_h + chip_gap + c.stringWidth(label, FONT_REGULAR, fs) + item_gap


# ── Gap / pregnancy badge helpers ─────────────────────────────────────────────

def _draw_inline_gap_badge(c: rl_canvas.Canvas, x_center: float, y_center: float,
                           n_days: int) -> None:
    """Draw a '· Nd gap ·' pill badge centred at (x_center, y_center)."""
    text = f"· {n_days}d no tests ·"
    fs = 7.0
    c.setFont(FONT_REGULAR, fs)
    tw  = c.stringWidth(text, FONT_REGULAR, fs)
    bw  = tw + 12.0
    bh  = 12.0
    bx  = x_center - bw / 2
    by  = y_center - bh / 2
    c.setFillColor(Color(1, 1, 1))
    c.roundRect(bx, by, bw, bh, 3, fill=1, stroke=0)
    c.setFillColor(_C_TEXT)
    c.drawString(bx + 6.0, by + 2.5, text)


def _draw_preg_gap_badge(c: rl_canvas.Canvas, x: float, y_center: float,
                         n_days: int, is_current: bool) -> float:
    """Draw pregnancy gap pill badge after the pregnancy tail CDs.
    Returns the right-edge x of the drawn badge."""
    if is_current:
        text = f"· {n_days}d pregnancy on {_today_str()} ·"
    else:
        text = f"· {n_days}d pregnancy ·"
    c.setFont(FONT_BOLD, 7)
    tw  = c.stringWidth(text, FONT_BOLD, 7)
    bw  = tw + 14
    bx  = x
    by  = y_center - 6
    c.setFillColor(_PREG_BADGE)
    c.roundRect(bx, by, bw, 12, 3, fill=1, stroke=0)
    c.setFillColor(Color(1, 1, 1))
    c.drawString(bx + 7, by + 2.5, text)
    return bx + bw


def _draw_cycle_end_line_rl(c: rl_canvas.Canvas, x: float,
                             chart_y: float, chart_h: float) -> None:
    """Draw the thin end-of-cycle vertical line + vertical 'End of Cycle' label
    in ReportLab coordinates. Used after pregnancy badges."""
    from reportlab.lib.colors import Color as _Color
    _teal = _Color(0.067, 0.176, 0.208, 0.7)
    _gray = _Color(0.72, 0.72, 0.72)
    # Line spans full chart height
    c.setStrokeColor(_teal)
    c.setLineWidth(0.9)
    c.line(x, chart_y, x, chart_y + chart_h)
    # Vertical "End of Cycle" label, centred on the line, just to its right
    c.saveState()
    c.translate(x + 5.0, chart_y + chart_h / 2)
    c.rotate(90)
    c.setFont(FONT_REGULAR, 4.5)
    c.setFillColor(_gray)
    tw = c.stringWidth("End of Cycle", FONT_REGULAR, 4.5)
    c.drawString(-tw / 2, -1.5, "End of Cycle")
    c.restoreState()


# ── Chart embed ───────────────────────────────────────────────────────────────

def _embed_chart(c: rl_canvas.Canvas, png: bytes,
                 x: float, y: float, w: float, h: float) -> None:
    img = ImageReader(io.BytesIO(png))
    c.drawImage(img, x, y, width=w, height=h,
                preserveAspectRatio=False, mask="auto")


# ── Per-cycle rendering ───────────────────────────────────────────────────────

def _render_cycle(
    c: rl_canvas.Canvas,
    cycle: Cycle,
    orientation: OrientationResult,
    content_w: float,
    y_top: float,          # RL y where this cycle block starts (top of label)
    chunk: tuple[int, int] | None = None,  # (start_cd, end_cd) or None = full
    is_last_chunk: bool = True,
    is_first_chunk: bool = True,
    is_current_pregnancy: bool = False,
    is_current_cycle: bool = False,
    show_year: bool = False,
) -> None:
    """
    Draw label + chart image for one cycle (or one chunk of a cycle).
    Handles gap badges drawn on top of the chart image.
    For pregnancy cycles: renders up to confirmed_cd + _PREG_TAIL_CDS then badge.

    End-of-cycle line rules:
      - current cycle (is_current_cycle=True): never drawn
      - past non-pregnancy cycles: drawn inside the chart PNG at the last CD
      - past pregnancy cycles: drawn in ReportLab after the pregnancy badge
    """
    cs, ce = chunk if chunk else (1, cycle.cycle_length)

    # ── Clip pregnancy cycles ─────────────────────────────────────────────────
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd:
        preg_end = cycle.pregnancy_confirmed_cd + _PREG_TAIL_CDS
        ce = min(ce, preg_end)

    # ── Cycle label ───────────────────────────────────────────────────────────
    label_y = y_top - _LABEL_H + 3
    s_date  = _fmt_date(cycle.start_date, show_year)
    e_date  = _fmt_date(cycle.end_date, show_year)

    base_label = f"{s_date} – {e_date}"
    if chunk and (cycle.cycle_length > orientation.axis_cds or
                  (cycle.is_pregnancy and cycle.pregnancy_confirmed_cd)):
        label_ce = cycle.cycle_length if cycle.is_pregnancy else ce
        base_label += f"  (CD{cs}–CD{label_ce})"
        if not is_first_chunk and not is_current_cycle:
            base_label += "  ·  continued"
    if is_current_cycle:
        base_label += "  ·  Ongoing Cycle"

    c.setFont(FONT_BOLD, _CYCLE_LABEL_FS)
    c.setFillColor(_C_TEXT)
    c.drawString(MARGIN, label_y, base_label)

    right_str = "" if is_current_cycle else f"{cycle.cycle_length} days"
    c.setFont(FONT_REGULAR, _CYCLE_LABEL_FS)
    rw = c.stringWidth(right_str, FONT_REGULAR, _CYCLE_LABEL_FS)
    c.drawString(MARGIN + content_w - rw, label_y, right_str)

    # ── Chart image ───────────────────────────────────────────────────────────
    # End marker in PNG: only for past non-pregnancy cycles (last chunk only).
    # Pregnancy cycles get the end line drawn in RL after the badge instead.
    _show_chart_end_marker = (
        is_last_chunk and not is_current_cycle and not cycle.is_pregnancy
    )
    chart_y = y_top - _LABEL_H - CHART_IMG_H   # RL y-bottom of chart
    png = render_hormone_chart(
        cycle=cycle,
        start_cd=cs,
        end_cd=ce,
        axis_cds=orientation.axis_cds,
        fig_width_pt=content_w,
        is_pregnancy=cycle.is_pregnancy,
        compress_gaps=True,
        show_cycle_end_marker=_show_chart_end_marker,
    )
    _embed_chart(c, png, MARGIN, chart_y, content_w, CHART_IMG_H)

    # ── Pregnancy gap badge (drawn over chart, immediately after 2-day tail) ────
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd and is_last_chunk:
        preg_days = cycle.cycle_length - ce  # remaining days not shown
        if preg_days > 0:
            cd1_x = CD1_P if orientation.axis_cds <= 33 else CD1_L
            full_rmap = {r.cycle_day: r for r in cycle.hormone_readings}
            _period_cds = ({s.cycle_day for s in cycle.symptom_logs
                            if s.flow and s.flow not in (None, "none")} |
                           {r.cycle_day for r in cycle.hormone_readings if r.fertility == "period"})
            gap_rngs = _find_hormone_gaps(full_rmap, cs, ce, period_cds=_period_cds)
            if gap_rngs:
                cd_to_cx, _, cdw_eff = _build_compressed_layout(
                    gap_rngs, cs, ce, content_w, cd1_x, 50.0, cdw_override=CD_W
                )
                badge_chart_x = next(
                    (cd_to_cx[cd] + cdw_eff / 2
                     for cd in range(ce, cs - 1, -1) if cd in cd_to_cx),
                    cd1_x + (ce - cs + 1) * CD_W
                )
            else:
                badge_chart_x = cd1_x + (ce - cs + 1) * CD_W
            badge_x = MARGIN + badge_chart_x
            badge_y = chart_y + CHART_IMG_H / 2
            badge_right = _draw_preg_gap_badge(
                c, badge_x, badge_y, preg_days, is_current_pregnancy
            )
            # End-of-cycle line after the badge — only for past (completed) cycles
            if not is_current_cycle:
                _draw_cycle_end_line_rl(c, badge_right + 4, chart_y, CHART_IMG_H)


def _block_height(cycle: Cycle, orientation: OrientationResult,
                  chunk: tuple[int, int] | None = None) -> float:
    """Total vertical space consumed by one cycle/chunk block."""
    return _LABEL_H + CHART_IMG_H + _CHART_GAP


# ── Main renderer ─────────────────────────────────────────────────────────────

def render_cycle_comparison(
    c: rl_canvas.Canvas,
    cycles: list[Cycle],
    orientation: OrientationResult,
    page_tracker,
    multi_year: bool = False,
) -> None:
    from ..pdf_builder import PageTracker

    if orientation.mode == PORTRAIT:
        page_w, page_h  = A4_PORTRAIT
        content_w       = CONTENT_W_PORTRAIT
        content_top     = 50.0
        footer_top      = 790.0
        charts_per_page = 3
    else:
        page_w, page_h  = A4_LANDSCAPE
        content_w       = CONTENT_W_LANDSCAPE
        content_top     = 52.0
        footer_top      = 543.0
        charts_per_page = 2

    content_top_rl = page_h - content_top
    footer_rl      = page_h - footer_top

    sorted_cycles  = sorted(cycles, key=lambda cy: cy.start_date)
    last_cycle     = sorted_cycles[-1] if sorted_cycles else None

    # ── First page ────────────────────────────────────────────────────────────
    page_tracker.new_page(c, orientation.mode, SECTION_NAME)

    y                = content_top_rl
    charts_on_page   = 0
    has_preg_on_page = False           # tracks whether current page has a preg cycle
    _page_legend_y   = y - _LEGEND_H  # reserved RL y for legend on this page
    y               -= _LEGEND_H + 4  # skip past reserved legend slot

    def _flush_legend() -> None:
        """Draw the legend for the current page at the pre-reserved y slot.
        Reads has_preg_on_page via closure — called just before showPage()."""
        _draw_legend(c, MARGIN, _page_legend_y, content_w, has_preg_on_page)

    def _new_page() -> None:
        nonlocal y, charts_on_page, has_preg_on_page, _page_legend_y
        # Draw legend for the page we're about to close (before showPage)
        _flush_legend()
        page_tracker.new_page(c, orientation.mode, SECTION_NAME)
        y                = content_top_rl
        charts_on_page   = 0
        has_preg_on_page = False
        _page_legend_y   = y - _LEGEND_H
        y               -= _LEGEND_H + 4

    # ── Iterate cycles ────────────────────────────────────────────────────────
    for cycle in sorted_cycles:
        is_current_cycle = (cycle == last_cycle)
        is_cur_preg      = (cycle.is_pregnancy and is_current_cycle)

        # Build list of chunks for this cycle (dynamic: gap pills compress space)
        if orientation.mode == LANDSCAPE:
            raw_chunks = get_dynamic_chunks(cycle)
        else:
            raw_chunks = [(1, cycle.cycle_length)]

        # Clip chunks for pregnancy
        if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd:
            preg_end   = cycle.pregnancy_confirmed_cd + _PREG_TAIL_CDS
            raw_chunks = [
                (cs, min(ce, preg_end))
                for cs, ce in raw_chunks
                if cs <= preg_end
            ]

        n_chunks = len(raw_chunks)

        for chunk_idx, (cs, ce) in enumerate(raw_chunks):
            is_last_chunk = (chunk_idx == n_chunks - 1)
            block_h = _LABEL_H + CHART_IMG_H + _CHART_GAP

            # Page break if needed (exclude trailing gap from space check)
            if charts_on_page >= charts_per_page or y - _LABEL_H - CHART_IMG_H < footer_rl:
                _new_page()

            # Mark pregnancy presence on current page before rendering
            if cycle.is_pregnancy:
                has_preg_on_page = True

            _render_cycle(
                c, cycle, orientation, content_w,
                y_top=y,
                chunk=(cs, ce),
                is_last_chunk=is_last_chunk,
                is_first_chunk=(chunk_idx == 0),
                is_current_pregnancy=is_cur_preg,
                is_current_cycle=is_current_cycle,
                show_year=multi_year,
            )

            y              -= block_h
            charts_on_page += 1

    # Draw legend for the last page (no showPage() will trigger it otherwise)
    _flush_legend()