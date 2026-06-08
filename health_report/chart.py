"""
Hormone chart renderer — matches demo SVG design.
Renders a 218pt-tall PNG (content_w wide).

Layout (SVG y, 0=top):
  0–13   : calendar date labels at weekly separator positions
 13–24   : (space)
 24–36   : vertical separator tick marks
 36–42   : transition to plot
 42–188  : main plot (phase bands, grid, hormone lines, data points)
188–197  : CD number labels (one per column)
197–208  : "Cycle Day" label
208–218  : phase indicator row (blood drops / coloured dots)
"""
from __future__ import annotations
import io
import math
import os
from datetime import date, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.font_manager as _fm
from matplotlib.path import Path
import numpy as np

# Register Resist Sans Text with matplotlib
_FONTS_DIR = os.path.join(os.path.dirname(__file__), "assets", "fonts")
for _f in ("ResistSansText-Regular.otf", "ResistSansText-Bold.otf",
           "ResistSansText-Light.otf", "ResistSansText-Medium.otf"):
    _fp = os.path.join(_FONTS_DIR, _f)
    if os.path.exists(_fp):
        _fm.fontManager.addfont(_fp)

matplotlib.rcParams["font.family"] = "Resist Sans Text"
matplotlib.rcParams["font.sans-serif"] = ["Resist Sans Text", "Helvetica", "Arial"]
try:
    from scipy.interpolate import CubicSpline
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

from .models import Cycle, HormoneReading
from .constants import HORMONE_COLORS

# ── Chart geometry ────────────────────────────────────────────────────────────
CHART_H    = 215.0   # fits 3 portrait / 2 landscape while keeping icon strip visible
HEADER_H   = 28.0
PLOT_BOT_Y = 178.0   # raised vs old 188 — creates visible gap strip below 0-line
CD_NUM_Y   = 197.0
CYC_DAY_Y  = 208.0
CD_W       = 16.0
CD1_P      = 20.0
CD1_L      = 21.0

# ── Gradient stops ────────────────────────────────────────────────────────────
_GRAD_TRANS = 0.105131
_GRAD_SOLID = 0.804584

# ── Phase band colours ────────────────────────────────────────────────────────
_BAND = {
    "high":      (206/255, 241/255, 219/255),
    "peak":      (223/255, 190/255, 248/255),
    "pdg_rise":  (179/255, 230/255, 239/255),
    "ovulation": (179/255, 230/255, 239/255),
    "pregnancy": (253/255, 208/255, 236/255),
}

# ── Phase indicator colours ───────────────────────────────────────────────────
_DOT = {
    "low":       (189/255, 193/255, 205/255),
    "high":      ( 16/255, 158/255, 111/255),
    "peak":      (136/255,  40/255, 226/255),
    "ovulation": ( 25/255, 137/255, 188/255),  # same blue as pdg_rise
    "pdg_rise":  ( 25/255, 137/255, 188/255),
    "pregnancy": (217/255, 107/255, 207/255),
}
_PERIOD = (239/255,  98/255,  98/255)
_HEART  = (217/255, 107/255, 207/255)

# ── Misc colours ──────────────────────────────────────────────────────────────
_SEP  = (189/255, 193/255, 205/255)
_GRID = (197/255, 204/255, 206/255)
_DARK = ( 17/255,  45/255,  53/255)
_MID  = (0.45, 0.45, 0.45)

# Gap threshold — same as orientation.py
_LINE_MAX_GAP  = 1   # only connect strictly consecutive CDs
_GAP_THRESHOLD = 28  # min untested CDs to show pill/badge


# ── Gap detection ─────────────────────────────────────────────────────────────

def _find_hormone_gaps(rmap: dict[int, HormoneReading],
                       start_cd: int, end_cd: int,
                       period_cds: set[int] | None = None,
                       ) -> list[tuple[int, int]]:
    """
    Return list of (gap_start_cd, gap_end_cd) inclusive for runs of
    consecutive CDs with no hormone data that are >= _GAP_THRESHOLD long.
    Period days always break a gap even when no hormone test was taken.
    """
    _period = period_cds or set()
    gaps: list[tuple[int, int]] = []
    run_start: int | None = None
    run_len = 0

    for cd in range(start_cd, end_cd + 1):
        r = rmap.get(cd)
        # CDs with only a fertility rating (no numeric hormone values) are still
        # "active" — they get rendered as individual bars, not swallowed by a gap pill.
        has_data = (r is not None and (r.has_hormone_data() or r.has_fertility_rating())) or cd in _period
        if has_data:
            if run_start is not None and run_len >= _GAP_THRESHOLD:
                gaps.append((run_start, cd - 1))
            run_start = None
            run_len = 0
        else:
            if run_start is None:
                run_start = cd
            run_len += 1

    if run_start is not None and run_len >= _GAP_THRESHOLD:
        gaps.append((run_start, end_cd))

    return gaps


def _split_into_segments(cds_with_vals: list[tuple[int, float]],
                         gap_ranges: list[tuple[int, int]]
                         ) -> list[list[tuple[int, float]]]:
    """
    Split a list of (cd, value) points into segments separated by gaps.
    Points whose cd falls inside a gap range are excluded.
    Each contiguous run of non-gap points becomes one segment.
    """
    if not gap_ranges:
        return [cds_with_vals] if cds_with_vals else []

    gap_set: set[int] = set()
    for gs, ge in gap_ranges:
        for cd in range(gs, ge + 1):
            gap_set.add(cd)

    segments: list[list[tuple[int, float]]] = []
    current: list[tuple[int, float]] = []

    for cd, val in cds_with_vals:
        if cd in gap_set:
            if current:
                segments.append(current)
                current = []
        else:
            current.append((cd, val))

    if current:
        segments.append(current)

    return [s for s in segments if s]


# ── Effective-fertility computation ──────────────────────────────────────────

def _compute_effective_fertility(
    full_rmap: dict,
    cycle_length: int,
    is_pregnancy: bool,
    pregnancy_confirmed_cd: int | None,
) -> dict[int, str | None]:
    """
    Compute effective fertility for all cycle CDs.
    Rule: from the first HF reading, propagate HF forward for 8 consecutive days,
    stopping early when Peak / PdG-rise / Ovulation is reached.
    Pregnancy CDs after confirmed_cd are always 'pregnancy'.
    """
    eff: dict[int, str | None] = {}
    for cd in range(1, cycle_length + 1):
        if is_pregnancy and pregnancy_confirmed_cd and cd > pregnancy_confirmed_cd:
            eff[cd] = "pregnancy"
        else:
            r = full_rmap.get(cd)
            eff[cd] = (r.fertility if r and r.fertility else None)

    # Find first HF day in the cycle
    first_hf: int | None = None
    for cd in range(1, cycle_length + 1):
        if eff.get(cd) == "high":
            first_hf = cd
            break

    if first_hf is not None:
        for i in range(8):
            target = first_hf + i
            if target > cycle_length:
                break
            curr = eff.get(target)
            # Stop propagation if a higher-priority phase is reached
            if curr in ("peak", "ovulation", "pdg_rise"):
                break
            # Fill untested or low days with HF
            if curr is None or curr == "low":
                eff[target] = "high"

    return eff


# ── Helpers ───────────────────────────────────────────────────────────────────

def _nice_max(vals: list[float], n: int = 5) -> float:
    if not vals:
        return 10.0
    raw = max(vals) * 1.2
    if raw <= 0:
        return 10.0
    mag = 10 ** max(0, math.floor(math.log10(raw / n)))
    step = math.ceil(raw / n / mag) * mag
    return max(step * n, 1.0)


def _m(svg_y: float) -> float:
    """SVG display-y → matplotlib y (0 = bottom)."""
    return CHART_H - svg_y


def _smooth_curve(xs: tuple, ys: tuple, tension: float = 0.35,
                  n_per_seg: int = 30) -> tuple[np.ndarray, np.ndarray]:
    """Catmull-Rom Bézier matching Chart.js tension algorithm."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    n = len(xs)
    if n < 2:
        return xs, ys

    out_x: list[np.ndarray] = []
    out_y: list[np.ndarray] = []

    for i in range(n - 1):
        p0 = np.array([xs[max(i - 1, 0)],     ys[max(i - 1, 0)]])
        p1 = np.array([xs[i],                  ys[i]])
        p2 = np.array([xs[i + 1],              ys[i + 1]])
        p3 = np.array([xs[min(i + 2, n - 1)],  ys[min(i + 2, n - 1)]])

        cp1 = p1 + tension * (p2 - p0) / 2
        cp2 = p2 - tension * (p3 - p1) / 2

        t = np.linspace(0, 1, n_per_seg, endpoint=(i == n - 2))
        tc = 1 - t
        seg_x = tc**3*p1[0] + 3*tc**2*t*cp1[0] + 3*tc*t**2*cp2[0] + t**3*p2[0]
        seg_y = tc**3*p1[1] + 3*tc**2*t*cp1[1] + 3*tc*t**2*cp2[1] + t**3*p2[1]
        out_x.append(seg_x)
        out_y.append(seg_y)

    return np.concatenate(out_x), np.concatenate(out_y)


# ── Gradient band ─────────────────────────────────────────────────────────────

def _draw_band(ax, xl: float, xr: float, rgb: tuple,
               bot: float, top: float) -> None:
    n = 256
    rgba = np.zeros((n, 1, 4))
    solid = 1.0 - _GRAD_SOLID
    trans = 1.0 - _GRAD_TRANS
    for i in range(n):
        t = i / (n - 1)
        a = 1.0 if t <= solid else (0.0 if t >= trans else
                                     1.0 - (t - solid) / (trans - solid))
        rgba[i, 0] = [rgb[0], rgb[1], rgb[2], a]
    ax.imshow(rgba, aspect="auto", extent=[xl, xr, bot, top],
              origin="lower", interpolation="bilinear", zorder=1)


# ── Left-edge fade ────────────────────────────────────────────────────────────

def _draw_fade(ax, w: float, bot: float, top: float) -> None:
    fade = min(w * 0.06, 30.0)
    n = 128
    rgba = np.zeros((1, n, 4))
    for i in range(n):
        t = i / (n - 1)
        a = max(0.0, (0.035 - t) / 0.035) * 0.85 if t < 0.035 else 0.0
        rgba[0, i] = [0.965, 0.965, 0.965, a]
    ax.imshow(rgba, aspect="auto", extent=[0, fade, bot, top],
              origin="lower", interpolation="bilinear", zorder=5)


# ── SVG path helpers ──────────────────────────────────────────────────────────

_DROP_V = np.array([
    [0.611, 3.850], [0.611, 3.850],
    [-0.106, 3.267], [-0.207, 2.209], [0.388, 1.502],
    [1.653, 0.0], [2.917, 1.502],
    [3.512, 2.209], [3.412, 3.267], [2.695, 3.850],
    [2.087, 4.342], [1.218, 4.342], [0.611, 3.850],
    [0.0, 0.0],
], dtype=float)
_DROP_C = [Path.MOVETO, Path.LINETO,
           Path.CURVE4, Path.CURVE4, Path.CURVE4,
           Path.LINETO, Path.LINETO,
           Path.CURVE4, Path.CURVE4, Path.CURVE4,
           Path.CURVE4, Path.CURVE4, Path.CURVE4,
           Path.CLOSEPOLY]
_DROP_O = np.array([1.653, 2.5])

_HEART_V = np.array([
    [4.402, 0.293],
    [3.987, -0.107], [3.325, -0.096], [2.924, 0.319],
    [2.361, 0.903], [1.799, 0.319],
    [1.397, -0.096], [0.736, -0.108], [0.320, 0.293],
    [-0.096, 0.694], [-0.108, 1.355], [0.293, 1.772],
    [2.361, 3.915], [4.429, 1.772],
    [4.830, 1.356], [4.818, 0.694], [4.402, 0.293],
    [0.0, 0.0],
], dtype=float)
_HEART_C = [Path.MOVETO,
            Path.CURVE4, Path.CURVE4, Path.CURVE4,
            Path.LINETO, Path.LINETO,
            Path.CURVE4, Path.CURVE4, Path.CURVE4,
            Path.CURVE4, Path.CURVE4, Path.CURVE4,
            Path.LINETO, Path.LINETO,
            Path.CURVE4, Path.CURVE4, Path.CURVE4,
            Path.CLOSEPOLY]
_HEART_O = np.array([2.361, 1.960])


def _icon(verts: np.ndarray, codes: list, origin: np.ndarray,
          cx: float, cy: float, scale: float = 1.0) -> Path:
    v = verts.copy()
    v -= origin
    v[:, 1] *= -1
    v *= scale
    v[:, 0] += cx
    v[:, 1] += cy
    return Path(v, codes)


# ── Gap badge in chart ────────────────────────────────────────────────────────

def _draw_gap_badge_in_chart(ax, mid_x: float, cd_label_y: float,
                              plot_bot: float, plot_top: float,
                              n_days: int, fs: float) -> None:
    text = f"· {n_days}d no tests ·"
    plot_mid_y = (plot_bot + plot_top) / 2

    # Text in the plot area (vertically centred in pill)
    ax.text(mid_x, plot_mid_y, text,
            ha="center", va="center",
            fontsize=fs + 1.5, color=(0.55, 0.55, 0.55),
            fontstyle="italic", zorder=9)

    # Text in the CD label row
    ax.text(mid_x, cd_label_y, text,
            ha="center", va="center",
            fontsize=fs, color=_MID,
            fontstyle="italic", zorder=9)


def _draw_gap_dividers(ax, gap_start_x: float, gap_end_x: float,
                       plot_bot: float, plot_top: float) -> None:
    """
    Draw subtle dashed vertical lines at the gap boundaries to visually
    separate the tested segments from the gap region.
    """
    for x in (gap_start_x, gap_end_x):
        ax.plot([x, x], [plot_bot, plot_top],
                color=_SEP, linewidth=0.6,
                linestyle=(0, (4, 4)),   # dashed
                alpha=0.7, zorder=3)


# ── Compressed layout helper ──────────────────────────────────────────────────

def _build_compressed_layout(
    gap_ranges: list[tuple[int, int]],
    start_cd: int,
    end_cd: int,
    fig_width_pt: float,
    cd1_x: float,
    gap_pill_w: float = 50.0,
    cdw_override: float | None = None,
) -> tuple[dict[int, float], list[tuple[float, float, int]], float]:
    """
    Build a compressed x-axis layout: each gap range is collapsed to gap_pill_w
    points. When cdw_override is set, every non-gap CD uses that fixed width
    (ensures all charts share the same scale); otherwise the remaining width is
    divided equally among active CDs.

    Returns (cd_to_cx, pills, cdw_eff).
    """
    gap_set: set[int] = set()
    gap_for_cd: dict[int, tuple[int, int]] = {}
    for gs, ge in gap_ranges:
        for cd in range(gs, ge + 1):
            gap_set.add(cd)
            gap_for_cd[cd] = (gs, ge)

    active_cds = [cd for cd in range(start_cd, end_cd + 1) if cd not in gap_set]
    n_active = len(active_cds)
    n_gaps   = len(gap_ranges)

    if n_active == 0:
        return {}, [], 16.0

    if cdw_override is not None:
        cdw_eff = cdw_override
    else:
        available = fig_width_pt - cd1_x - n_gaps * gap_pill_w
        cdw_eff   = max(8.0, available / n_active)

    cd_to_cx: dict[int, float] = {}
    pills: list[tuple[float, float, int]] = []
    processed: set[tuple[int, int]] = set()
    x = cd1_x

    for cd in range(start_cd, end_cd + 1):
        if cd in gap_set:
            gap = gap_for_cd[cd]
            if gap not in processed:
                x_left = x
                x += gap_pill_w
                pills.append((x_left, x, gap[1] - gap[0] + 1))
                processed.add(gap)
        else:
            cd_to_cx[cd] = x + cdw_eff / 2
            x += cdw_eff

    return cd_to_cx, pills, cdw_eff


# ── Main render ───────────────────────────────────────────────────────────────

def render_hormone_chart(
    cycle: Cycle,
    start_cd: int,
    end_cd: int,
    axis_cds: int,
    fig_width_pt: float,
    fig_height_pt: float = CHART_H,
    dpi: int = 150,
    is_pregnancy: bool = False,
    cd_width: float | None = None,
    cd1_center_x: float | None = None,
    compress_gaps: bool = True,
    gap_pill_width: float = 50.0,
    forced_gap_ranges: list[tuple[int, int]] | None = None,
    show_cycle_end_marker: bool = False,
    show_axis_annotations: bool = True,
) -> bytes:
    """Render one hormone chart; returns PNG bytes.

    compress_gaps=True (Section 3): gap regions are collapsed to gap_pill_width
    points so active CD segments sit visually adjacent with just a pill between.

    show_cycle_end_marker: when True, draws a thin vertical line + "End of Cycle"
      label after the last CD if unused axis space remains (Section 2 only).
    """
    cd1_x = cd1_center_x if cd1_center_x is not None else (CD1_P if axis_cds <= 33 else CD1_L)
    cdw   = cd_width if cd_width is not None else CD_W

    fig = plt.figure(figsize=(fig_width_pt / 72.0, fig_height_pt / 72.0), dpi=dpi)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, fig_width_pt)
    ax.set_ylim(0, fig_height_pt)
    ax.axis("off")

    plot_top = _m(HEADER_H)
    plot_bot = _m(PLOT_BOT_Y)

    # ── Reading / flow maps ───────────────────────────────────────────────────
    rmap: dict[int, HormoneReading] = {
        r.cycle_day: r for r in cycle.hormone_readings
        if start_cd <= r.cycle_day <= end_cd
    }
    flow_cds: set[int] = {
        sl.cycle_day for sl in cycle.symptom_logs
        if start_cd <= sl.cycle_day <= end_cd
        and sl.flow and sl.flow not in ("none", "")
    }
    flow_cds |= {
        r.cycle_day for r in cycle.hormone_readings
        if start_cd <= r.cycle_day <= end_cd and r.fertility == "period"
    }
    sex_cds: set[int] = {
        sl.cycle_day for sl in cycle.symptom_logs
        if start_cd <= sl.cycle_day <= end_cd
        and sl.sex is not None and sl.sex not in ("none", "")
    }

    # ── Detect gaps ───────────────────────────────────────────────────────────
    if forced_gap_ranges is not None:
        gap_ranges = forced_gap_ranges
    else:
        period_cds = {sl.cycle_day for sl in cycle.symptom_logs
                      if start_cd <= sl.cycle_day <= end_cd
                      and sl.flow and sl.flow not in (None, "none")}
        period_cds |= {r.cycle_day for r in cycle.hormone_readings
                       if start_cd <= r.cycle_day <= end_cd and r.fertility == "period"}
        gap_ranges = _find_hormone_gaps(rmap, start_cd, end_cd, period_cds=period_cds)

    gap_cd_set: set[int] = set()
    for gs, ge in gap_ranges:
        for cd in range(gs, ge + 1):
            gap_cd_set.add(cd)

    # ── Compressed layout ────────────────────────────────────────────────────
    if compress_gaps and gap_ranges:
        cd_to_cx, comp_pills, cdw_eff = _build_compressed_layout(
            gap_ranges, start_cd, end_cd, fig_width_pt, cd1_x, gap_pill_width,
            cdw_override=cdw,
        )
    else:
        cd_to_cx, comp_pills, cdw_eff = {}, [], cdw

    def _cx(cd: int) -> float:
        if compress_gaps and gap_ranges and cd in cd_to_cx:
            return cd_to_cx[cd]
        # Position relative to start_cd so non-first chunks render at the left edge
        return cd1_x + (cd - start_cd) * cdw

    # ── Effective fertility (8-day HF propagation) ───────────────────────────
    full_rmap = {r.cycle_day: r for r in cycle.hormone_readings}
    eff_fert  = _compute_effective_fertility(
        full_rmap, cycle.cycle_length, is_pregnancy, cycle.pregnancy_confirmed_cd
    )

    # ── Axis scaling — 3-axis system matching production app ─────────────────
    # Left  (y2): E3G only  — [0, 700] default; shrinks to [0, 350] if max < 300
    # Right (y3): PdG + LH + FSH — fixed [0, 70], extends if any value > 70
    # BBT   (y1): dynamic mean ± deviation; fallback [98.0, 99.4]

    e3g_vals  = [r.e3g for r in rmap.values() if r.e3g is not None]
    right_raw = [v for r in rmap.values()
                 for v in [r.pdg, r.lh, r.fsh] if v is not None]
    bbt_vals  = [r.bbt for r in rmap.values() if r.bbt is not None]

    # y2 — E3G
    if e3g_vals and max(e3g_vals) < 300:
        e3g_max = 350
    else:
        e3g_max = 700

    # y3 — PdG / LH / FSH
    base_right_max = 70
    if right_raw and max(right_raw) > base_right_max:
        right_max = math.ceil(max(right_raw) / 10) * 10
    else:
        right_max = base_right_max

    # y1 — BBT
    if bbt_vals and len(bbt_vals) >= 1:
        bbt_mean = sum(bbt_vals) / len(bbt_vals)
        bbt_dev  = max(max(bbt_vals) - bbt_mean, bbt_mean - min(bbt_vals))
        step     = 0.6
        bbt_dev  = math.ceil(bbt_dev / step) * step
        bbt_lo   = bbt_mean - bbt_dev - step
        bbt_hi   = bbt_mean + bbt_dev
        if bbt_hi - bbt_lo < 0.5:
            bbt_lo, bbt_hi = 98.0, 99.4
    else:
        bbt_lo, bbt_hi = 98.0, 99.4

    dh = plot_top - plot_bot

    def e3g_y(v: float) -> float:
        return plot_bot + (v / e3g_max) * dh

    def right_y(v: float) -> float:
        return plot_bot + (v / right_max) * dh

    def bbt_y(v: float) -> float:
        span = bbt_hi - bbt_lo
        return plot_bot + ((v - bbt_lo) / span) * dh if span > 0 else plot_bot

    # ── Phase bands ───────────────────────────────────────────────────────────
    for cd in range(start_cd, end_cd + 1):
        if cd in gap_cd_set:
            continue
        fert = eff_fert.get(cd)
        rgb  = _BAND.get(fert or "")
        if rgb:
            xl = _cx(cd) - cdw_eff / 2
            _draw_band(ax, xl, xl + cdw_eff, rgb, 0, plot_top)

    # ── Left-edge fade ────────────────────────────────────────────────────────
    _draw_fade(ax, fig_width_pt, 0, plot_top)

    # ── Horizontal grid lines ─────────────────────────────────────────────────
    for k in range(1, 6):
        gy = plot_bot + (k / 6.0) * dh
        ax.axhline(gy, color=_GRID, linewidth=0.35, alpha=0.55, zorder=2)

    # ── Weekly separator lines + date labels ─────────────────────────────────
    # Count active (non-gap) CDs and draw both a vertical separator and a
    # calendar date label at every 7th active CD.  Using active-CD counting
    # instead of fixed calendar offsets means a qualifying gap can never
    # "absorb" all weekly positions and leave a chart with no lines — every
    # section of 7+ visible CDs always gets its own weekly rhythm.
    try:
        cyc_start = date.fromisoformat(cycle.start_date)
    except Exception:
        cyc_start = None

    fs_date      = max(5.5, fig_width_pt / 110)
    date_y       = _m(7)
    active_count = 0

    for _wcd in range(start_cd, end_cd + 1):
        if _wcd in gap_cd_set:
            continue
        active_count += 1
        if active_count % 7 == 0:
            sx = _cx(_wcd) + cdw_eff / 2          # right edge of this CD
            ax.plot([sx, sx], [0, plot_top],
                    color=_SEP, linewidth=0.3, zorder=3)
            ax.plot([sx, sx], [_m(28), _m(19)],
                    color=_SEP, linewidth=0.3, zorder=3)
            if cyc_start:
                d = cyc_start + timedelta(days=_wcd - 1)
                ax.text(_cx(_wcd), date_y, d.strftime("%b %-d"),
                        ha="center", va="top", fontsize=fs_date,
                        color=_DARK, zorder=10)

    # ── Gap shading / pills ───────────────────────────────────────────────────
    GAP_PILL_W = 64.0

    if compress_gaps and comp_pills:
        for x_left, x_right, _ in comp_pills:
            ax.fill_betweenx([plot_bot, plot_top], x_left, x_right,
                             color=(0.91, 0.91, 0.91), alpha=0.85, zorder=2)
            for x in (x_left, x_right):
                ax.plot([x, x], [plot_bot, plot_top],
                        color=_SEP, linewidth=0.5, zorder=3)
    else:
        for gs, ge in gap_ranges:
            mid_x   = (_cx(gs) + _cx(ge)) / 2
            pill_x1 = mid_x - GAP_PILL_W / 2
            pill_x2 = mid_x + GAP_PILL_W / 2
            ax.fill_betweenx([plot_bot, plot_top], pill_x1, pill_x2,
                             color=(0.91, 0.91, 0.91), alpha=0.85, zorder=2)
            for x in (pill_x1, pill_x2):
                ax.plot([x, x], [plot_bot, plot_top],
                        color=_SEP, linewidth=0.5, zorder=3)

    # ── End-of-cycle marker (Section 2 only) ─────────────────────────────────
    # Thin vertical line at the last CD boundary + vertical "End of Cycle" label.
    # When the cycle ends inside a gap pill, anchor the line at the pill's right edge.
    if show_cycle_end_marker:
        if compress_gaps and gap_ranges and end_cd in gap_cd_set and comp_pills:
            _end_x = next(
                (comp_pills[i][1]
                 for i, (gs, ge) in enumerate(gap_ranges)
                 if gs <= end_cd <= ge and i < len(comp_pills)),
                _cx(end_cd) + cdw_eff / 2,
            )
        else:
            _end_x = _cx(end_cd) + cdw_eff / 2
        _space  = fig_width_pt - _end_x
        if _space > 8:
            ax.plot([_end_x, _end_x], [0, plot_top],
                    color=(0.067, 0.176, 0.208), linewidth=0.9,
                    alpha=0.7, zorder=12)
            if _space >= 18:
                _lbl_fs = max(4.5, fig_width_pt / 130)
                ax.text(_end_x + 5.0, (plot_top + plot_bot) / 2, "End of Cycle",
                        rotation=90, ha="center", va="center",
                        fontsize=_lbl_fs, color=(0.72, 0.72, 0.72),
                        fontweight="normal", zorder=12)

    # ── Y-axis value labels ───────────────────────────────────────────────────
    # Left  (E3G, y2) : right-aligned just before the first bar column.
    # Right (PdG/LH/FSH, y3): left-aligned just after the last bar column,
    #   clamped so the label never overflows the figure boundary.
    # Right (BBT, y1): same right anchor as PdG/LH/FSH, gray, smaller font.
    fs = max(5.5, fig_width_pt / 140)
    _YNUM_COLOR = (0.15, 0.15, 0.15)
    e3g_tick_step  = 50  if e3g_max <= 350 else 100
    right_tick_step = 10

    # Right-axis anchor — clamped so the widest label ("70" ≈ 7 pt) fits inside
    # the figure even when the bar area is very close to the right edge (portrait).
    _right_tick_x = min(cd1_x + axis_cds * cdw_eff + 3.0, fig_width_pt - 8.0)
    _bbt_tick_x = _right_tick_x - 13.0   # BBT column, left of PdG/LH/FSH

    # Draw right-axis (PdG/LH/FSH) ticks
    for tick in range(right_tick_step, right_max + 1, right_tick_step):
        gy = right_y(tick)
        if plot_bot <= gy <= plot_top:
            ax.text(_right_tick_x, gy, str(tick),
                    ha="left", va="center", fontsize=fs, color=_YNUM_COLOR,
                    fontweight="bold", zorder=10)

    # Draw left-axis (E3G) ticks — right-aligned just before the first bar
    _left_tick_x = cd1_x - cdw_eff / 2 - 2.0
    for tick in range(e3g_tick_step, e3g_max + 1, e3g_tick_step):
        gy = e3g_y(tick)
        if plot_bot <= gy <= plot_top:
            ax.text(_left_tick_x, gy, str(tick),
                    ha="right", va="center", fontsize=fs, color=_YNUM_COLOR,
                    fontweight="bold", zorder=10)

    # "0" labels at plot bottom
    ax.text(_right_tick_x, plot_bot, "0",
            ha="left", va="center", fontsize=fs, color=_YNUM_COLOR,
            fontweight="bold", zorder=10)
    ax.text(_left_tick_x, plot_bot, "0",
            ha="right", va="center", fontsize=fs, color=_YNUM_COLOR,
            fontweight="bold", zorder=10)
    ax.axhline(plot_bot, color=_GRID, linewidth=0.35, alpha=0.55, zorder=2)

    # ── BBT y-axis ticks (right side, gray, 0.5°F steps) ─────────────────────
    if bbt_vals:
        _BBT_CLR = (0.55, 0.55, 0.55)
        bbt_tick_start = math.ceil(bbt_lo * 2) / 2
        bbt_tick_val   = bbt_tick_start
        while bbt_tick_val <= bbt_hi + 0.001:
            gy = bbt_y(bbt_tick_val)
            if plot_bot < gy < plot_top:
                ax.text(_bbt_tick_x, gy, f"{bbt_tick_val:.1f}",
                        ha="right", va="center", fontsize=fs - 0.5,
                        color=_BBT_CLR, zorder=10)
            bbt_tick_val = round(bbt_tick_val + 0.5, 1)

    # ── Hormone lines + data circles ──────────────────────────────────────────
    to_y   = {"e3g": e3g_y, "pdg": right_y, "lh": right_y, "fsh": right_y}
    r_circ = 1.96466

    for attr, yf_fn in to_y.items():
        color = HORMONE_COLORS[attr]

        all_pts = [
            (cd, yf_fn(v))
            for cd in range(start_cd, end_cd + 1)
            if cd in rmap and (v := getattr(rmap[cd], attr)) is not None
        ]
        if not all_pts:
            continue

        # Split into segments: at gap boundaries (compressed) or large CD jumps (normal)
        segments: list[list] = []
        current = [all_pts[0]]
        for i in range(1, len(all_pts)):
            prev_cd = all_pts[i - 1][0]
            cur_cd  = all_pts[i][0]
            should_split = cur_cd - prev_cd > _LINE_MAX_GAP
            if should_split:
                segments.append(current)
                current = [all_pts[i]]
            else:
                current.append(all_pts[i])
        segments.append(current)

        for seg in segments:
            xs = [_cx(cd) for cd, _ in seg]
            ys = [yv for _, yv in seg]
            if len(xs) >= 2:
                xf, yf_vals = _smooth_curve(tuple(xs), tuple(ys), tension=0.35)
                ax.plot(xf, yf_vals, color=color, linewidth=0.982,
                        solid_capstyle="round", zorder=5)
            for x, yv in zip(xs, ys):
                ax.add_patch(plt.Circle((x, yv), r_circ,
                                        facecolor=color, edgecolor="#F6F6FA",
                                        linewidth=0.5, zorder=7))

    # ── Top-corner hormone axis annotations ───────────────────────────────────
    # Left axis (y2) = E3G only; Right axis (y3) = PdG / LH / FSH
    # BBT(°F) label centred above the chart when BBT data is present.
    # Suppressed for Section 2 (show_axis_annotations=False) where the
    # chart is used in a comparison layout without an external dot legend.
    if show_axis_annotations:
        ann_y  = plot_top + 16
        fs_ann = fs + 2.0
        _cw = fs_ann * 0.60
        _sw = fs_ann * 0.32

        ax.text(3.0, ann_y, "E3G", ha="left", va="top", fontsize=fs_ann,
                color=HORMONE_COLORS["e3g"], fontweight="bold", zorder=10)

        if bbt_vals:
            ax.text(_bbt_tick_x, plot_top - 4.3, "BBT(°F)",
                    ha="right", va="top", fontsize=fs_ann - 1.0,
                    color=(0.55, 0.55, 0.55), fontweight="bold", zorder=10)

        _rann = [
            ("PdG", HORMONE_COLORS["pdg"]),
            ("/",   _MID),
            ("LH",  HORMONE_COLORS["lh"]),
            ("/",   _MID),
            ("FSH", HORMONE_COLORS["fsh"]),
        ]
        total_w = sum((_sw if t == "/" else len(t) * _cw) + 0.6 for t, _ in _rann)
        rx = fig_width_pt - 3.0 - total_w
        for _txt, _col in _rann:
            ax.text(rx, ann_y, _txt, ha="left", va="top", fontsize=fs_ann,
                    color=_col, fontweight="bold", zorder=10)
            rx += (_sw if _txt == "/" else len(_txt) * _cw) + 0.6

    # ── BBT line — dashed gray, rendered on y1 scale ─────────────────────────
    bbt_pts = [
        (_cx(cd), bbt_y(rmap[cd].bbt))
        for cd in range(start_cd, end_cd + 1)
        if cd in rmap and rmap[cd].bbt is not None and cd not in gap_cd_set
    ]
    if len(bbt_pts) >= 2:
        bbt_xs = [p[0] for p in bbt_pts]
        bbt_ys = [p[1] for p in bbt_pts]
        # Split into segments at gaps (non-consecutive CDs)
        bbt_segs: list[list] = []
        bbt_cur = [bbt_pts[0]]
        bbt_cds = [cd for cd in range(start_cd, end_cd + 1)
                   if cd in rmap and rmap[cd].bbt is not None and cd not in gap_cd_set]
        for i in range(1, len(bbt_cds)):
            if bbt_cds[i] - bbt_cds[i - 1] > _LINE_MAX_GAP:
                bbt_segs.append(bbt_cur)
                bbt_cur = [bbt_pts[i]]
            else:
                bbt_cur.append(bbt_pts[i])
        bbt_segs.append(bbt_cur)
        for seg in bbt_segs:
            # Always draw dots at every actual BBT reading (even isolated single points)
            ax.plot([p[0] for p in seg], [p[1] for p in seg],
                    color=(0.6, 0.6, 0.6), linestyle="none",
                    marker="o", markersize=2.2, zorder=7)
            if len(seg) >= 2:
                xf, yf_vals = _smooth_curve(
                    tuple(p[0] for p in seg), tuple(p[1] for p in seg), tension=0.35
                )
                ax.plot(xf, yf_vals, color=(0.6, 0.6, 0.6), linewidth=0.8,
                        linestyle=(0, (4, 2, 1, 2)),
                        solid_capstyle="round", zorder=6)
    elif len(bbt_pts) == 1:
        ax.add_patch(plt.Circle(bbt_pts[0], r_circ,
                                facecolor=(0.6, 0.6, 0.6), edgecolor="#F6F6FA",
                                linewidth=0.5, zorder=7))

    # ── CD number labels row ──────────────────────────────────────────────────
    fs_cd = 5.5
    cd_label_y = _m(188.5)   # shifted up to fit within CHART_H=215

    for cd in range(start_cd, end_cd + 1):
        if cd in gap_cd_set:
            continue
        lx   = _cx(cd)
        fert = eff_fert.get(cd) or "low"
        txt_clr = (_DOT.get(fert, _DOT["low"])
                   if fert in ("high", "peak", "pdg_rise", "ovulation")
                   else _DARK)
        ax.text(lx, cd_label_y, str(cd),
                ha="center", va="center", fontsize=fs_cd,
                color=txt_clr, fontweight="bold", zorder=9)

    # ── Gap badge text in CD label row ────────────────────────────────────────
    if compress_gaps and comp_pills:
        for x_left, x_right, n_days in comp_pills:
            mid_x = (x_left + x_right) / 2
            _draw_gap_badge_in_chart(ax, mid_x, cd_label_y,
                                     plot_bot, plot_top, n_days, fs_cd + 0.5)
    else:
        for gs, ge in gap_ranges:
            mid_x  = (_cx(gs) + _cx(ge)) / 2
            n_days = ge - gs + 1
            _draw_gap_badge_in_chart(ax, mid_x, cd_label_y,
                                     plot_bot, plot_top, n_days, fs_cd + 0.5)

    # ── "Cycle Day" label — vertical, left of CD1 ───────────────────────────
    ax.text(6.0, cd_label_y, "CD", ha="center", va="center",
            fontsize=fs + 0.3, color=_MID, rotation=0, zorder=9)

    # ── Phase indicator row ───────────────────────────────────────────────────
    dot_r   = 1.65278
    dot_cy  = _m(202.0)   # ~13pt from bottom, closer to CD numbers
    drop_cy = _m(204.0)

    for cd in range(start_cd, end_cd + 1):
        if cd in gap_cd_set:
            continue
        cx   = _cx(cd)
        fert = eff_fert.get(cd)

        if cd in flow_cds:
            p = _icon(_DROP_V, _DROP_C, _DROP_O, cx, drop_cy, 1.0)
            ax.add_patch(mpatches.PathPatch(p, facecolor=_PERIOD,
                                            edgecolor="none", zorder=8))
        elif cd in sex_cds:
            p = _icon(_HEART_V, _HEART_C, _HEART_O, cx, dot_cy, 0.9)
            ax.add_patch(mpatches.PathPatch(p, facecolor=_HEART,
                                            edgecolor="none", zorder=8))
        else:
            clr = _DOT.get(fert or "low", _DOT["low"])
            ax.add_patch(plt.Circle((cx, dot_cy), dot_r,
                                    facecolor=clr, edgecolor="none", zorder=8))

    # (weekly separator lines and date labels are drawn together in the
    #  "Weekly separator lines + date labels" block above)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi,
                facecolor="white", edgecolor="none",
                bbox_inches=None)
    plt.close(fig)
    buf.seek(0)
    return buf.read()