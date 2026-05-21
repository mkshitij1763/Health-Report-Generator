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
_LABEL_H       = 10.0   # height above chart image for cycle label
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


def _fmt_date(s: str) -> str:
    try:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%b %-d")
    except Exception:
        return s


def _today_str() -> str:
    return date.today().strftime("%b %-d, %Y")


# ── Legend ────────────────────────────────────────────────────────────────────

def _draw_legend(c: rl_canvas.Canvas, x: float, y: float,
                 content_w: float, has_pregnancy: bool) -> None:
    """Fertility chips (left) + hormone dots (right)."""
    chip_h   = 10.0
    chip_r   = 2.5
    chip_gap = 5.0
    item_gap = 8.0
    fs       = 7.0

    fertility_items = [
        ("Low fertility",  _C_LOW),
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

    # Hormone dots — right-aligned
    hormone_items = [
        ("PdG", HORMONE_COLORS["pdg"]),
        ("LH",  HORMONE_COLORS["lh"]),
        ("FSH", HORMONE_COLORS["fsh"]),
        ("E3G", HORMONE_COLORS["e3g"]),
    ]
    dot_r   = 3.5
    h_gap   = 5.0
    right_w = sum(
        dot_r * 2 + h_gap + c.stringWidth(lbl, FONT_REGULAR, fs) + item_gap
        for lbl, _ in hormone_items
    )
    hx     = x + content_w - right_w
    dot_cy = y + chip_h / 2
    for label, rgb in hormone_items:
        c.setFillColor(_c(rgb))
        c.circle(hx + dot_r, dot_cy, dot_r, fill=1, stroke=0)
        c.setFont(FONT_REGULAR, fs)
        c.setFillColor(_C_TEXT)
        c.drawString(hx + dot_r * 2 + h_gap, y + 2, label)
        hx += dot_r * 2 + h_gap + c.stringWidth(label, FONT_REGULAR, fs) + item_gap


# ── Gap / pregnancy badge helpers ─────────────────────────────────────────────

def _draw_inline_gap_badge(c: rl_canvas.Canvas, x_center: float, y_center: float,
                           n_days: int) -> None:
    """Draw a '· Nd gap ·' pill badge centred at (x_center, y_center)."""
    text = f"· {n_days}d gap ·"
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
                         n_days: int, is_current: bool) -> None:
    """Draw pregnancy gap pill badge after the pregnancy tail CDs."""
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
    is_current_pregnancy: bool = False,
) -> None:
    """
    Draw label + chart image for one cycle (or one chunk of a cycle).
    Handles gap badges drawn on top of the chart image.
    For pregnancy cycles: renders up to confirmed_cd + _PREG_TAIL_CDS then badge.
    """
    cs, ce = chunk if chunk else (1, cycle.cycle_length)

    # ── Clip pregnancy cycles ─────────────────────────────────────────────────
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd:
        preg_end = cycle.pregnancy_confirmed_cd + _PREG_TAIL_CDS
        ce = min(ce, preg_end)

    # ── Cycle label ───────────────────────────────────────────────────────────
    label_y = y_top - _LABEL_H + 3
    s_date  = _fmt_date(cycle.start_date)
    e_date  = _fmt_date(cycle.end_date)

    base_label = f"Cycle  {s_date} – {e_date}"
    if chunk and (cycle.cycle_length > orientation.axis_cds or
                  (cycle.is_pregnancy and cycle.pregnancy_confirmed_cd)):
        base_label += f"  (CD{cs}–CD{ce})"

    c.setFont(FONT_BOLD, 8)
    c.setFillColor(_C_TEXT)
    c.drawString(MARGIN, label_y, base_label)

    # Days / Pregnancy label on the right
    if cycle.is_pregnancy:
        right_str = "Pregnancy"
    else:
        right_str = f"{cycle.cycle_length} days"
    c.setFont(FONT_REGULAR, 8)
    rw = c.stringWidth(right_str, FONT_REGULAR, 8)
    c.drawString(MARGIN + content_w - rw, label_y, right_str)

    # ── Chart image ───────────────────────────────────────────────────────────
    chart_y = y_top - _LABEL_H - CHART_IMG_H   # RL y-bottom of chart
    png = render_hormone_chart(
        cycle=cycle,
        start_cd=cs,
        end_cd=ce,
        axis_cds=orientation.axis_cds,
        fig_width_pt=content_w,
        is_pregnancy=cycle.is_pregnancy,
        compress_gaps=True,
    )
    _embed_chart(c, png, MARGIN, chart_y, content_w, CHART_IMG_H)

    # ── Pregnancy gap badge (drawn over chart, immediately after 2-day tail) ────
    if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd and is_last_chunk:
        preg_days = cycle.cycle_length - ce  # remaining days not shown
        if preg_days > 0:
            cd1_x = CD1_P if orientation.axis_cds <= 33 else CD1_L
            full_rmap = {r.cycle_day: r for r in cycle.hormone_readings}
            gap_rngs = _find_hormone_gaps(full_rmap, cs, ce)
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
            _draw_preg_gap_badge(c, badge_x, badge_y, preg_days, is_current_pregnancy)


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
) -> None:
    from ..pdf_builder import PageTracker

    if orientation.mode == PORTRAIT:
        page_w, page_h  = A4_PORTRAIT
        content_w       = CONTENT_W_PORTRAIT
        content_top     = 66.0
        footer_top      = 790.0
        charts_per_page = 3
    else:
        page_w, page_h  = A4_LANDSCAPE
        content_w       = CONTENT_W_LANDSCAPE
        content_top     = 58.0
        footer_top      = 543.0
        charts_per_page = 2

    content_top_rl = page_h - content_top
    footer_rl      = page_h - footer_top

    sorted_cycles  = sorted(cycles, key=lambda cy: cy.start_date)
    has_pregnancy  = any(cy.is_pregnancy for cy in sorted_cycles)
    last_cycle     = sorted_cycles[-1] if sorted_cycles else None

    # ── First page ────────────────────────────────────────────────────────────
    page_tracker.new_page(c, orientation.mode, SECTION_NAME)

    y              = content_top_rl
    charts_on_page = 0

    def _draw_page_legend() -> None:
        nonlocal y
        _draw_legend(c, MARGIN, y - _LEGEND_H, content_w, has_pregnancy)
        y -= _LEGEND_H + 4

    def _new_page() -> None:
        nonlocal y, charts_on_page
        page_tracker.new_page(c, orientation.mode, SECTION_NAME)
        y              = content_top_rl
        charts_on_page = 0
        _draw_page_legend()

    _draw_page_legend()

    # ── Iterate cycles ────────────────────────────────────────────────────────
    for cycle in sorted_cycles:
        is_cur_preg = (cycle.is_pregnancy and cycle == last_cycle)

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

            _render_cycle(
                c, cycle, orientation, content_w,
                y_top=y,
                chunk=(cs, ce),
                is_last_chunk=is_last_chunk,
                is_current_pregnancy=is_cur_preg,
            )

            y              -= block_h
            charts_on_page += 1