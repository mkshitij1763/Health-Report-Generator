"""
Section 4 — Daily Symptom Logs.
Per-cycle: hormone chart + day-by-day symptom grid, grouped by category.
"""

from __future__ import annotations
import io
from datetime import datetime, timedelta
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader

from ..models import Cycle, SymptomLog
from ..orientation import OrientationResult, get_dynamic_chunks_s4
from ..chart import (render_hormone_chart, CHART_H as CHART_IMG_H,
                     _build_compressed_layout,
                     _compute_effective_fertility,
                     CD_W)
from ..constants import (
    A4_PORTRAIT, A4_LANDSCAPE,
    MARGIN, CONTENT_W_PORTRAIT, CONTENT_W_LANDSCAPE,
    FONT_BOLD, FONT_REGULAR,
    PORTRAIT, LANDSCAPE,
)

SECTION_NAME = "Daily Symptom Logs"

# ── Layout (from demo_symptoms_dimensions.pdf) ────────────────────────────────
_CELL_W        = 15.0    # fixed 15pt per cycle day
_CYCLE_LABEL_FS = 9      # font size for the "Apr 2 – Apr 25" date label above each chart
_CHART_LABEL_H = 17.0    # strip height for that label; label sits at (y - _CHART_LABEL_H + 3)
_CAT_HDR_H     = 12.0    # category header row height

# X-axis bar: two 12pt sub-rows
_XAXIS_DATE_H  = 12.0
_XAXIS_CD_H    = 12.0
_XAXIS_H       = _XAXIS_DATE_H + _XAXIS_CD_H   # 24pt

_ROW_H      = 12.0   # uniform sub-row height
_CAT_GAP    = 4.0    # gap between categories
_GAP_PILL_W = 50.0   # gap pill width — must match chart's gap_pill_width

# Label column: content_w − axis_cds × _CELL_W  (52pt portrait / 74pt landscape)

# ── Colors ────────────────────────────────────────────────────────────────────
_C_DARK       = Color(17/255,  45/255,  53/255)
_C_GRAY       = Color(0.50, 0.50, 0.50)
_C_LGRAY      = Color(0.65, 0.65, 0.65)
_C_XAXIS_BG   = Color(0.96, 0.96, 0.97)
_C_CAT_HDR_BG = Color(0.93, 0.93, 0.95)
_C_ROW_SEP    = Color(0.82, 0.82, 0.84)
_C_WEEK_SEP   = Color(0.70, 0.70, 0.73)
_PREG_BADGE   = Color(0.851, 0.420, 0.812)

# Phase background tints
_PHASE_BG: dict[str, Color | None] = {
    "low":       None,
    "high":      Color(0.88, 0.97, 0.90),
    "peak":      Color(0.97, 0.90, 1.00),
    "pdg_rise":  Color(0.86, 0.97, 1.00),
    "ovulation": Color(0.86, 0.97, 1.00),
    "pregnancy": Color(0.99, 0.92, 0.98),
}

# Flow intensity — 4 shades of red (light → very heavy)
_FLOW_COLORS: dict[str, Color] = {
    "light":      Color(0.98, 0.75, 0.75),
    "medium":     Color(0.93, 0.40, 0.40),
    "heavy":      Color(0.82, 0.12, 0.12),
    "very_heavy": Color(0.55, 0.04, 0.04),
}

# Dot colors per category
_DOT: dict[str, Color] = {
    "flow":              Color(0.82, 0.12, 0.12),  # fallback (used only if value unknown)
    "pelvic_pain":       Color(0.45, 0.45, 0.50),
    "sex":               Color(0.91, 0.12, 0.55),
    "sex_drive":         Color(0.91, 0.12, 0.55),
    "vaginal_discharge": Color(0.49, 0.18, 0.80),
    "mood":              Color(0.10, 0.46, 0.82),
    "symptoms":          Color(0.15, 0.65, 0.60),
    "pregnancy_test_positive": Color(0.91, 0.12, 0.55),
    "pregnancy_test_negative": Color(0.15, 0.65, 0.60),
}

# ── Category definitions ───────────────────────────────────────────────────────
SYMPTOM_CATEGORIES = [
    {
        "name": "Flow",
        "type": "flow",
        "rows": [("Intensity", "flow", None)],
    },
    {
        "name": "Pelvic Pain",
        "type": "pelvic_pain",
        "rows": [
            ("Severe",   "pelvic_pain", "severe"),
            ("Moderate", "pelvic_pain", "moderate"),
            ("Light",    "pelvic_pain", "light"),
            ("None",     "pelvic_pain", "none"),
        ],
    },
    {
        "name": "Sex",
        "type": "sex",
        "rows": [
            ("Unprotected", "sex", "unprotected"),
            ("Protected",   "sex", "protected"),
        ],
    },
    {
        "name": "Sex Drive",
        "type": "sex_drive",
        "rows": [
            ("High",   "sex_drive", "high"),
            ("Medium", "sex_drive", "medium"),
            ("Low",    "sex_drive", "low"),
        ],
    },
    {
        "name": "Vaginal Discharge",
        "type": "vaginal_discharge",
        "rows": [
            ("Creamy",    "vaginal_discharge", "creamy"),
            ("Sticky",    "vaginal_discharge", "sticky"),
            ("Egg-white", "vaginal_discharge", "eggwhite"),
            ("Watery",    "vaginal_discharge", "watery"),
            ("Clumpy",    "vaginal_discharge", "clumpy"),
            ("Foul odor", "vaginal_discharge", "foul_odor"),
        ],
    },
    {
        "name": "Mood",
        "type": "mood",
        "rows": [
            ("Calm",               "mood", "calm"),
            ("Happy",              "mood", "happy"),
            ("Low energy",         "mood", "low_energy"),
            ("Mood swings",        "mood", "mood_swings"),
            ("Anxious",            "mood", "anxious"),
            ("Irritated",          "mood", "irritated"),
            ("Sad",                "mood", "sad"),
            ("Energetic",          "mood", "energetic"),
            ("Obsessive thoughts", "mood", "obsessive_thoughts"),
            ("Very self-critical", "mood", "very_self_critical"),
            ("Depressed",          "mood", "depressed"),
            ("Frisky",             "mood", "frisky"),
            ("Pathetic",           "mood", "pathetic"),
            ("Feeling guilty",     "mood", "feeling_guilty"),
            ("Confused",           "mood", "confused"),
        ],
    },
    {
        "name": "Symptoms",
        "type": "symptoms",
        "rows": [
            ("Cramps",         "symptoms", "cramps"),
            ("Headache",       "symptoms", "headache"),
            ("Acne",           "symptoms", "acne"),
            ("Backache",       "symptoms", "backache"),
            ("Fatigue",        "symptoms", "fatigue"),
            ("Cravings",       "symptoms", "cravings"),
            ("Insomnia",       "symptoms", "insomnia"),
            ("Nausea",         "symptoms", "nausea"),
            ("Abdominal pain", "symptoms", "abdominal_pain"),
            ("Bloating",       "symptoms", "bloating"),
        ],
    },
    {
        "name": "Pregnancy test",
        "type": "pregnancy_test",
        "rows": [
            ("Negative", "pregnancy_test", "negative"),
            ("Positive", "pregnancy_test", "positive"),
        ],
    },
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_date(s: str, show_year: bool = False) -> str:
    try:
        fmt = "%b %-d, %Y" if show_year else "%b %-d"
        return datetime.strptime(s, "%Y-%m-%d").strftime(fmt)
    except Exception:
        return s


def _cd_to_date(cycle: Cycle, cd: int) -> str:
    try:
        base = datetime.strptime(cycle.start_date, "%Y-%m-%d")
        d = base + timedelta(days=cd - 1)
        return d.strftime("%b %-d")
    except Exception:
        try:
            base = datetime.strptime(cycle.start_date, "%Y-%m-%d")
            d = base + timedelta(days=cd - 1)
            return d.strftime("%b %d").replace(" 0", " ")
        except Exception:
            return ""


def _embed_chart(c: rl_canvas.Canvas, png_bytes: bytes,
                 x: float, y: float, w: float, h: float) -> None:
    img = ImageReader(io.BytesIO(png_bytes))
    c.drawImage(img, x, y, width=w, height=h, preserveAspectRatio=False, mask="auto")


def _get_symptom_value(log: SymptomLog | None, attr: str,
                       match_val: str | None) -> bool:
    if log is None:
        return False
    val = getattr(log, attr, None)
    if val is None:
        return False
    if isinstance(val, list):
        if match_val is None:
            return bool(val)
        return match_val in val
    if match_val is None:
        # Treat the string "none" as no data
        return bool(val) and str(val).lower() != "none"
    return str(val).lower() == match_val.lower()


def _get_visible_rows(cat: dict, cycle: Cycle,
                      start_cd: int, end_cd: int,
                      symptom_map: dict) -> list:
    visible = []
    for row_def in cat["rows"]:
        attr, match_val = row_def[1], (row_def[2] if len(row_def) > 2 else None)
        has = any(
            _get_symptom_value(symptom_map.get(cd), attr, match_val)
            for cd in range(start_cd, end_cd + 1)
        )
        if has:
            visible.append(row_def)
    return visible


def _category_has_data(cat: dict, cycle: Cycle) -> bool:
    symptom_map = {s.cycle_day: s for s in cycle.symptom_logs}
    return bool(_get_visible_rows(cat, cycle, 1, cycle.cycle_length, symptom_map))


def _find_combined_gaps(
    rmap: dict,
    smap: dict,
    start_cd: int,
    end_cd: int,
    threshold: int = 28,
) -> list[tuple[int, int]]:
    """Return gap ranges where NEITHER hormone tests NOR symptom logs exist for
    >= threshold consecutive CDs.  Symptom logs break the gap, matching the
    user-facing rule: gap starts from the day after the last logged symptom."""
    gaps = []
    run_start: int | None = None
    run_len = 0
    for cd in range(start_cd, end_cd + 1):
        has_data = (cd in rmap) or (cd in smap)
        if has_data:
            if run_start is not None and run_len >= threshold:
                gaps.append((run_start, run_start + run_len - 1))
            run_start = None
            run_len = 0
        else:
            if run_start is None:
                run_start = cd
            run_len += 1
    if run_start is not None and run_len >= threshold:
        gaps.append((run_start, run_start + run_len - 1))
    return gaps


def _get_compr(cycle: Cycle, start_cd: int, end_cd: int,
               label_col_w: float, content_w: float):
    """Return (gap_ranges, gap_cd_set, cd_to_cx, comp_pills, cdw_eff) or None.

    Uses COMBINED gap detection (hormone + symptom) so symptom-only CDs within
    a no-test period are shown normally rather than collapsed into the gap pill.
    """
    rmap = {r.cycle_day: r for r in cycle.hormone_readings
            if start_cd <= r.cycle_day <= end_cd}
    smap = {s.cycle_day: s for s in cycle.symptom_logs
            if start_cd <= s.cycle_day <= end_cd}
    gap_ranges = _find_combined_gaps(rmap, smap, start_cd, end_cd)
    if not gap_ranges:
        return None
    gap_cd_set = {cd for gs, ge in gap_ranges for cd in range(gs, ge + 1)}
    cd_to_cx, comp_pills, cdw_eff = _build_compressed_layout(
        gap_ranges, start_cd, end_cd, content_w, label_col_w, _GAP_PILL_W,
        cdw_override=_CELL_W,
    )
    return (gap_ranges, gap_cd_set, cd_to_cx, comp_pills, cdw_eff)


# ── X-axis bar ────────────────────────────────────────────────────────────────

def _draw_xaxis_bar(c: rl_canvas.Canvas, x: float, y_bottom: float,
                    content_w: float, cycle: Cycle,
                    start_cd: int, end_cd: int,
                    cell_w: float, label_col_w: float,
                    compr=None) -> None:
    y_top  = y_bottom + _XAXIS_H
    grid_x = x + label_col_w

    c.setFillColor(_C_XAXIS_BG)
    c.rect(x, y_bottom, content_w, _XAXIS_H, fill=1, stroke=0)

    c.setStrokeColor(_C_ROW_SEP)
    c.setLineWidth(0.4)
    c.line(x, y_top,    x + content_w, y_top)
    c.line(x, y_bottom, x + content_w, y_bottom)

    y_mid = y_bottom + _XAXIS_CD_H
    c.setLineWidth(0.25)
    c.line(x, y_mid, x + content_w, y_mid)

    c.setLineWidth(0.4)
    c.line(grid_x, y_bottom, grid_x, y_top)

    c.setFont(FONT_REGULAR, 6)
    c.setFillColor(_C_GRAY)
    tw = c.stringWidth("Date", FONT_REGULAR, 6)
    c.drawString(x + label_col_w - tw - 4, y_mid + _XAXIS_DATE_H * 0.3, "Date")

    c.setFont(FONT_REGULAR, 5.5)
    tw = c.stringWidth("Cycle day", FONT_REGULAR, 5.5)
    c.drawString(x + label_col_w - tw - 4, y_bottom + _XAXIS_CD_H * 0.25, "Cycle day")

    if compr:
        _, gap_cd_set, cd_to_cx, comp_pills, cdw_eff = compr

        # Gap pill columns
        for px_left, px_right, n_days in comp_pills:
            pdf_left = x + px_left
            pw = px_right - px_left
            c.setFillColor(Color(0.91, 0.91, 0.91))
            c.rect(pdf_left, y_bottom, pw, _XAXIS_H, fill=1, stroke=0)
            c.setStrokeColor(_C_ROW_SEP)
            c.setLineWidth(0.3)
            c.line(pdf_left,      y_bottom, pdf_left,      y_top)
            c.line(pdf_left + pw, y_bottom, pdf_left + pw, y_top)
            text = f"· {n_days}d no tests ·"
            c.setFont(FONT_REGULAR, 5.0)
            c.setFillColor(_C_GRAY)
            tw = c.stringWidth(text, FONT_REGULAR, 5.0)
            c.drawString(pdf_left + (pw - tw) / 2, y_bottom + _XAXIS_CD_H * 0.25, text)

        # Active CD columns
        active_cds = [cd for cd in range(start_cd, end_cd + 1) if cd not in gap_cd_set]
        for col_idx, cd in enumerate(active_cds):
            cd_cx = x + cd_to_cx[cd]          # PDF center of this CD column
            col_left = cd_cx - cdw_eff / 2

            if col_idx > 0 and col_idx % 7 == 0:
                c.setStrokeColor(_C_WEEK_SEP)
                c.setLineWidth(0.5)
                c.line(col_left, y_bottom, col_left, y_top)

            if col_idx % 7 == 0:
                date_str = _cd_to_date(cycle, cd)
                c.setFont(FONT_BOLD, 5.5)
                c.setFillColor(_C_DARK)
                c.drawString(col_left + 1.5, y_mid + _XAXIS_DATE_H * 0.28, date_str)

            cd_str = str(cd)
            c.setFont(FONT_REGULAR, 5.5)
            c.setFillColor(_C_DARK)
            tw = c.stringWidth(cd_str, FONT_REGULAR, 5.5)
            c.drawString(cd_cx - tw / 2, y_bottom + _XAXIS_CD_H * 0.25, cd_str)
    else:
        # Non-compressed: iterate all CDs sequentially
        cx = grid_x
        for cd in range(start_cd, end_cd + 1):
            col_idx = cd - start_cd

            if col_idx > 0 and col_idx % 7 == 0:
                c.setStrokeColor(_C_WEEK_SEP)
                c.setLineWidth(0.5)
                c.line(cx, y_bottom, cx, y_top)

            if col_idx % 7 == 0:
                date_str = _cd_to_date(cycle, cd)
                c.setFont(FONT_BOLD, 5.5)
                c.setFillColor(_C_DARK)
                c.drawString(cx + 1.5, y_mid + _XAXIS_DATE_H * 0.28, date_str)

            cd_str = str(cd)
            c.setFont(FONT_REGULAR, 5.5)
            c.setFillColor(_C_DARK)
            tw = c.stringWidth(cd_str, FONT_REGULAR, 5.5)
            c.drawString(cx + (cell_w - tw) / 2, y_bottom + _XAXIS_CD_H * 0.25, cd_str)

            cx += cell_w

    c.setLineWidth(0.5)


# ── Phase background strips ───────────────────────────────────────────────────

def _draw_phase_strips(c: rl_canvas.Canvas, grid_x: float,
                       y_top: float, y_bottom: float,
                       start_cd: int, end_cd: int, cell_w: float,
                       cycle: Cycle, compr=None) -> None:
    full_rmap = {r.cycle_day: r for r in cycle.hormone_readings}
    eff_fert  = _compute_effective_fertility(
        full_rmap, cycle.cycle_length, cycle.is_pregnancy, cycle.pregnancy_confirmed_cd
    )
    h = y_top - y_bottom

    if compr:
        _, gap_cd_set, cd_to_cx, _, cdw_eff = compr
        active_cds = [cd for cd in range(start_cd, end_cd + 1) if cd not in gap_cd_set]
        for col_idx, cd in enumerate(active_cds):
            cd_cx    = MARGIN + cd_to_cx[cd]
            col_left = cd_cx - cdw_eff / 2
            fert = eff_fert.get(cd)
            if fert and fert != "low":
                bg = _PHASE_BG.get(fert)
                if bg:
                    c.setFillColor(bg)
                    c.rect(col_left, y_bottom, cdw_eff, h, fill=1, stroke=0)
            if col_idx > 0 and col_idx % 7 == 0:
                c.setStrokeColor(_C_WEEK_SEP)
                c.setLineWidth(0.5)
                c.line(col_left, y_bottom, col_left, y_top)
    else:
        cx = grid_x
        for cd in range(start_cd, end_cd + 1):
            col_idx = cd - start_cd
            fert = eff_fert.get(cd)
            if fert and fert != "low":
                bg = _PHASE_BG.get(fert)
                if bg:
                    c.setFillColor(bg)
                    c.rect(cx, y_bottom, cell_w, h, fill=1, stroke=0)
            if col_idx > 0 and col_idx % 7 == 0:
                c.setStrokeColor(_C_WEEK_SEP)
                c.setLineWidth(0.5)
                c.line(cx, y_bottom, cx, y_top)
            cx += cell_w

    c.setLineWidth(0.5)


# ── Standard row (uniform dots) ───────────────────────────────────────────────

def _draw_standard_row(c: rl_canvas.Canvas, x: float, y_top: float,
                       row_def: tuple, cycle: Cycle,
                       start_cd: int, end_cd: int,
                       cell_w: float, row_h: float, mode: str,
                       label_col_w: float, content_w: float,
                       compr=None) -> None:
    _, attr, match_val = row_def
    symptom_map = {s.cycle_day: s for s in cycle.symptom_logs}
    grid_x = x + label_col_w
    dot_r  = 2.5 if mode == PORTRAIT else 3.5
    cy     = y_top - row_h / 2

    is_flow = (attr == "flow" and match_val is None)
    if attr == "pregnancy_test":
        dot_pos = _DOT["pregnancy_test_positive"]
        dot_neg = _DOT["pregnancy_test_negative"]
    elif not is_flow:
        dot_color = _DOT.get(attr, _C_DARK)

    def _flow_col(s) -> Color | None:
        if s is None:
            return None
        val = (getattr(s, "flow", None) or "").lower().replace(" ", "_")
        if val in ("none", ""):
            return None
        return _FLOW_COLORS.get(val, _DOT["flow"])

    if compr:
        _, gap_cd_set, cd_to_cx, _, cdw_eff = compr
        for cd in range(start_cd, end_cd + 1):
            if cd in gap_cd_set:
                continue
            s = symptom_map.get(cd)
            if is_flow:
                col = _flow_col(s)
                if col is None:
                    continue
            elif _get_symptom_value(s, attr, match_val):
                col = (dot_pos if match_val == "positive" else dot_neg) if attr == "pregnancy_test" else dot_color
            else:
                continue
            c.setFillColor(col)
            c.circle(MARGIN + cd_to_cx[cd], cy, dot_r, fill=1, stroke=0)
        grid_w = content_w - label_col_w
    else:
        cx = grid_x
        for cd in range(start_cd, end_cd + 1):
            s = symptom_map.get(cd)
            if is_flow:
                col = _flow_col(s)
                if col is not None:
                    c.setFillColor(col)
                    c.circle(cx + cell_w / 2, cy, dot_r, fill=1, stroke=0)
            elif _get_symptom_value(s, attr, match_val):
                col = (dot_pos if match_val == "positive" else dot_neg) if attr == "pregnancy_test" else dot_color
                c.setFillColor(col)
                c.circle(cx + cell_w / 2, cy, dot_r, fill=1, stroke=0)
            cx += cell_w
        grid_w = (end_cd - start_cd + 1) * cell_w

    y_bottom = y_top - row_h
    c.setStrokeColor(_C_ROW_SEP)
    c.setLineWidth(0.25)
    c.line(x + label_col_w, y_bottom, x + label_col_w + grid_w, y_bottom)


# ── Category ──────────────────────────────────────────────────────────────────

def _draw_category(c: rl_canvas.Canvas, x: float, y_top: float,
                   cat: dict, visible_rows: list,
                   cycle: Cycle, start_cd: int, end_cd: int,
                   cell_w: float, row_h: float, mode: str,
                   label_col_w: float, content_w: float,
                   compr=None) -> None:
    full_grid_w = content_w - label_col_w
    c.setFillColor(_C_CAT_HDR_BG)
    c.rect(x + label_col_w, y_top - _CAT_HDR_H, full_grid_w, _CAT_HDR_H, fill=1, stroke=0)

    c.setFont(FONT_BOLD, 7)
    c.setFillColor(_C_DARK)
    tw = c.stringWidth(cat["name"], FONT_BOLD, 7)
    c.drawString(x + label_col_w - tw - 4, y_top - _CAT_HDR_H + 4, cat["name"])

    y = y_top - _CAT_HDR_H
    fs_sub = 5.5 if mode == PORTRAIT else 6.5

    for row_def in visible_rows:
        sub_label = row_def[0]
        c.setFont(FONT_REGULAR, fs_sub)
        c.setFillColor(_C_LGRAY)
        tw = c.stringWidth(sub_label, FONT_REGULAR, fs_sub)
        c.drawString(x + label_col_w - tw - 4, y - row_h * 0.5 - 1, sub_label)
        _draw_standard_row(c, x, y, row_def, cycle, start_cd, end_cd,
                           cell_w, row_h, mode, label_col_w, content_w, compr=compr)
        y -= row_h


def _category_pixel_height(cat: dict, visible_rows: list) -> float:
    return _CAT_HDR_H + len(visible_rows) * _ROW_H


def _today_str() -> str:
    from datetime import date
    return date.today().strftime("%b %-d, %Y")


def _draw_preg_badge(c, x: float, y_center: float, n_days: int, is_current: bool) -> None:
    text = (f"· {n_days}d pregnancy on {_today_str()} ·" if is_current
            else f"· {n_days}d pregnancy ·")
    c.setFont(FONT_BOLD, 7)
    tw = c.stringWidth(text, FONT_BOLD, 7)
    bw = tw + 14
    c.setFillColor(_PREG_BADGE)
    c.roundRect(x, y_center - 6, bw, 12, 3, fill=1, stroke=0)
    c.setFillColor(Color(1, 1, 1))
    c.drawString(x + 7, y_center - 3.5, text)


def _draw_no_symptoms_bar(c: rl_canvas.Canvas, x: float, y: float, w: float) -> None:
    """Draw a light-gray notice bar. y is the top edge in ReportLab coords."""
    bar_h = 30.0
    c.setFillColor(Color(0.96, 0.96, 0.96))
    c.roundRect(x, y - bar_h, w, bar_h, 4, fill=1, stroke=0)
    text = "No Symptoms Logged in this Cycle"
    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(Color(0.45, 0.45, 0.45))
    tw = c.stringWidth(text, FONT_REGULAR, 9)
    c.drawString(x + (w - tw) / 2, y - bar_h / 2 - 3, text)


# ── Page renderer ──────────────────────────────────────────────────────────────

def _render_symptom_page(
    c: rl_canvas.Canvas,
    cycle: Cycle,
    orientation: OrientationResult,
    mode: str,
    content_w: float,
    page_h: float,
    content_top: float,
    footer_from_top: float,
    show_chart: bool,
    chart_chunk: tuple[int, int],
    categories_to_draw: list[dict],
    start_cd: int,
    end_cd: int,
    cell_w: float,
    label_col_w: float,
    compr=None,
    preg_badge: tuple | None = None,  # (badge_x, badge_y_center, n_days, is_current)
    show_year: bool = False,
    is_current_cycle: bool = False,
) -> list[dict]:
    y_content_top = page_h - content_top
    y_footer_top  = page_h - footer_from_top

    y = y_content_top

    # ── Cycle label + hormone chart ──────────────────────────────────────────
    if show_chart:
        s_date   = _fmt_date(cycle.start_date, show_year)
        e_date   = _fmt_date(cycle.end_date, show_year)
        label    = f"Cycle  {s_date} – {e_date}"
        if cycle.is_pregnancy:
            label += "  •  Pregnancy"
        if is_current_cycle:
            label += "  ·  Ongoing Cycle"
        days_str = "" if is_current_cycle else f"{cycle.cycle_length} days"

        label_y = y - _CHART_LABEL_H + 3
        c.setFont(FONT_BOLD, _CYCLE_LABEL_FS)
        c.setFillColor(_C_DARK)
        c.drawString(MARGIN, label_y, label)
        c.setFont(FONT_REGULAR, _CYCLE_LABEL_FS)
        days_w = c.stringWidth(days_str, FONT_REGULAR, _CYCLE_LABEL_FS)
        c.drawString(MARGIN + content_w - days_w, label_y, days_str)
        y -= _CHART_LABEL_H

        chart_y_bottom = y - CHART_IMG_H
        if compr:
            # Compressed: pass the same combined gap_ranges the grid uses so the
            # chart and symptom grid columns stay perfectly aligned.
            png = render_hormone_chart(
                cycle=cycle,
                start_cd=chart_chunk[0],
                end_cd=chart_chunk[1],
                axis_cds=orientation.axis_cds,
                fig_width_pt=content_w,
                is_pregnancy=cycle.is_pregnancy,
                cd_width=cell_w,
                cd1_center_x=label_col_w,
                compress_gaps=True,
                gap_pill_width=_GAP_PILL_W,
                forced_gap_ranges=compr[0],
            )
        else:
            png = render_hormone_chart(
                cycle=cycle,
                start_cd=chart_chunk[0],
                end_cd=chart_chunk[1],
                axis_cds=orientation.axis_cds,
                fig_width_pt=content_w,
                is_pregnancy=cycle.is_pregnancy,
                cd_width=cell_w,
                cd1_center_x=label_col_w + cell_w / 2,
            )
        _embed_chart(c, png, MARGIN, chart_y_bottom, content_w, CHART_IMG_H)

        # Pregnancy badge over chart (last chunk only)
        if preg_badge is not None:
            bx, by, nd, is_cur = preg_badge
            _draw_preg_badge(c, bx, by, nd, is_cur)

        y -= CHART_IMG_H + 4

    # ── Determine which categories fit on this page ───────────────────────────
    symptom_map = {s.cycle_day: s for s in cycle.symptom_logs}
    available_h = y - y_footer_top - _XAXIS_H * 2 - 6

    cats_with_rows: list[tuple[dict, list]] = []
    remaining: list[dict] = []
    used_h = 0.0

    for i, cat in enumerate(categories_to_draw):
        vis = _get_visible_rows(cat, cycle, start_cd, end_cd, symptom_map)
        if not vis:
            continue
        cat_h = _category_pixel_height(cat, vis) + _CAT_GAP
        if used_h + cat_h > available_h + 2:
            remaining = categories_to_draw[i:]
            break
        cats_with_rows.append((cat, vis))
        used_h += cat_h

    # ── Top x-axis bar ────────────────────────────────────────────────────────
    _draw_xaxis_bar(c, MARGIN, y - _XAXIS_H, content_w, cycle,
                    start_cd, end_cd, cell_w, label_col_w, compr=compr)
    y -= _XAXIS_H

    # ── Phase background strips ───────────────────────────────────────────────
    grid_height = used_h + _CAT_GAP + 2
    _draw_phase_strips(c, MARGIN + label_col_w, y, y - grid_height,
                       start_cd, end_cd, cell_w, cycle, compr=compr)

    # ── Categories ────────────────────────────────────────────────────────────
    for cat, vis in cats_with_rows:
        _draw_category(c, MARGIN, y, cat, vis, cycle,
                       start_cd, end_cd, cell_w, _ROW_H, mode, label_col_w, content_w,
                       compr=compr)
        y -= _category_pixel_height(cat, vis) + _CAT_GAP

    # ── Bottom x-axis bar ─────────────────────────────────────────────────────
    _draw_xaxis_bar(c, MARGIN, y - _XAXIS_H, content_w, cycle,
                    start_cd, end_cd, cell_w, label_col_w, compr=compr)

    return remaining


# ── Public entry point ─────────────────────────────────────────────────────────

def render_symptom_logs(
    c: rl_canvas.Canvas,
    cycles: list[Cycle],
    orientation: OrientationResult,
    page_tracker,
    multi_year: bool = False,
) -> None:
    from ..pdf_builder import PageTracker

    sorted_cycles = sorted(cycles, key=lambda cy: cy.start_date)
    last_cycle = sorted_cycles[-1] if sorted_cycles else None
    mode = orientation.mode

    if mode == PORTRAIT:
        page_w, page_h  = A4_PORTRAIT
        content_w       = CONTENT_W_PORTRAIT
        content_top     = 66.0
        footer_from_top = 790.0
    else:
        page_w, page_h  = A4_LANDSCAPE
        content_w       = CONTENT_W_LANDSCAPE
        content_top     = 58.0
        footer_from_top = 543.0

    axis_cds    = orientation.axis_cds
    cell_w      = _CELL_W
    label_col_w = content_w - axis_cds * cell_w

    for cycle in sorted_cycles:
        is_current = (cycle == last_cycle)
        is_cur_preg = (cycle.is_pregnancy and is_current)
        active_cats = [
            cat for cat in SYMPTOM_CATEGORIES
            if _category_has_data(cat, cycle)
        ]

        if orientation.mode == LANDSCAPE:
            chart_chunks = get_dynamic_chunks_s4(cycle)
        else:
            chart_chunks = [(1, cycle.cycle_length)]

        # Clip pregnancy cycles: show up to last (hormone test or symptom log) in preg zone
        if cycle.is_pregnancy and cycle.pregnancy_confirmed_cd:
            last_test = max(
                (r.cycle_day for r in cycle.hormone_readings
                 if r.cycle_day > cycle.pregnancy_confirmed_cd and r.has_hormone_data()),
                default=0,
            )
            last_sym = max(
                (s.cycle_day for s in cycle.symptom_logs
                 if s.cycle_day > cycle.pregnancy_confirmed_cd),
                default=0,
            )
            preg_end = max(last_test, last_sym, cycle.pregnancy_confirmed_cd + 2)
            chart_chunks = [
                (cs, min(ce, preg_end))
                for cs, ce in chart_chunks
                if cs <= preg_end
            ]

        # No symptom data for this cycle: show chart + notice bar, skip grid
        if not active_cats:
            page_tracker.new_page(c, mode, SECTION_NAME)
            cs, ce = chart_chunks[0]
            compr = _get_compr(cycle, cs, ce, label_col_w, content_w)
            _y = page_h - content_top
            _label = f"Cycle  {_fmt_date(cycle.start_date, multi_year)} – {_fmt_date(cycle.end_date, multi_year)}"
            if is_current:
                _label += "  ·  Ongoing Cycle"
            _days  = "" if is_current else f"{cycle.cycle_length} days"
            _ly    = _y - _CHART_LABEL_H + 3
            c.setFont(FONT_BOLD, _CYCLE_LABEL_FS)
            c.setFillColor(_C_DARK)
            c.drawString(MARGIN, _ly, _label)
            c.setFont(FONT_REGULAR, _CYCLE_LABEL_FS)
            _dw = c.stringWidth(_days, FONT_REGULAR, _CYCLE_LABEL_FS)
            c.drawString(MARGIN + content_w - _dw, _ly, _days)
            _y -= _CHART_LABEL_H
            _kw = dict(cycle=cycle, start_cd=cs, end_cd=ce,
                       axis_cds=orientation.axis_cds, fig_width_pt=content_w,
                       is_pregnancy=cycle.is_pregnancy, cd_width=cell_w)
            if compr:
                _png = render_hormone_chart(**_kw, cd1_center_x=label_col_w,
                                            compress_gaps=True, gap_pill_width=_GAP_PILL_W,
                                            forced_gap_ranges=compr[0])
            else:
                _png = render_hormone_chart(**_kw, cd1_center_x=label_col_w + cell_w / 2)
            _embed_chart(c, _png, MARGIN, _y - CHART_IMG_H, content_w, CHART_IMG_H)
            _y -= CHART_IMG_H + 10
            _draw_no_symptoms_bar(c, MARGIN, _y, content_w)
            continue

        last_chunk_pair = chart_chunks[-1] if chart_chunks else None

        for chunk_start, chunk_end in chart_chunks:
            remaining_cats = list(active_cats)  # fresh category list for each chunk

            # Compressed layout when chunk has large gaps (≥28 CDs without data)
            compr = _get_compr(cycle, chunk_start, chunk_end, label_col_w, content_w)

            # Pregnancy badge for last chunk
            preg_badge = None
            if (cycle.is_pregnancy and cycle.pregnancy_confirmed_cd
                    and (chunk_start, chunk_end) == last_chunk_pair):
                preg_days = cycle.cycle_length - chunk_end
                if preg_days > 0:
                    if compr:
                        _, _, cd_to_cx, _, cdw_eff = compr
                        badge_chart_x = next(
                            (cd_to_cx[cd] + cdw_eff / 2
                             for cd in range(chunk_end, chunk_start - 1, -1)
                             if cd in cd_to_cx),
                            label_col_w + (chunk_end - chunk_start + 1) * cell_w,
                        )
                    else:
                        badge_chart_x = label_col_w + (chunk_end - chunk_start + 1) * cell_w
                    chart_y_bottom = (page_h - content_top) - _CHART_LABEL_H - CHART_IMG_H
                    preg_badge = (
                        MARGIN + badge_chart_x,
                        chart_y_bottom + CHART_IMG_H / 2,
                        preg_days,
                        is_cur_preg,
                    )

            page_tracker.new_page(c, mode, SECTION_NAME)
            remaining_cats = _render_symptom_page(
                c=c,
                cycle=cycle,
                orientation=orientation,
                mode=mode,
                content_w=content_w,
                page_h=page_h,
                content_top=content_top,
                footer_from_top=footer_from_top,
                show_chart=True,  # always show chart for first page of each chunk
                chart_chunk=(chunk_start, chunk_end),
                categories_to_draw=remaining_cats,
                start_cd=chunk_start,
                end_cd=chunk_end,
                cell_w=cell_w,
                label_col_w=label_col_w,
                compr=compr,
                preg_badge=preg_badge,
                show_year=multi_year,
                is_current_cycle=is_current,
            )

            while remaining_cats:
                page_tracker.new_page(c, mode, SECTION_NAME)
                remaining_cats = _render_symptom_page(
                    c=c,
                    cycle=cycle,
                    orientation=orientation,
                    mode=mode,
                    content_w=content_w,
                    page_h=page_h,
                    content_top=content_top,
                    footer_from_top=footer_from_top,
                    show_chart=False,
                    chart_chunk=(chunk_start, chunk_end),
                    categories_to_draw=remaining_cats,
                    start_cd=chunk_start,
                    end_cd=chunk_end,
                    cell_w=cell_w,
                    label_col_w=label_col_w,
                    compr=compr,
                    show_year=multi_year,
                    is_current_cycle=is_current,
                )
