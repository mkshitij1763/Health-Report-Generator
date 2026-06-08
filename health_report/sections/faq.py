"""Section 5 — FAQ (static content matching demo PDFs exactly)."""

from __future__ import annotations
import os
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color

from ..orientation import OrientationResult
from ..constants import (
    A4_PORTRAIT, A4_LANDSCAPE, PORTRAIT,
    MARGIN, CONTENT_W_PORTRAIT, CONTENT_W_LANDSCAPE,
    FONT_BOLD, FONT_REGULAR,
)

SECTION_NAME = "FAQ"
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
Q1_IMAGE_PATH = os.path.join(ASSETS_DIR, "FAQ_Q1_image.png")

# ── Colors (from demo PDF analysis) ─────────────────────────────────────────
_BG = Color(0.98, 0.98, 0.98)          # off-white page background
_WHITE = Color(1, 1, 1)                 # card fill
_DARK = Color(0.1, 0.1, 0.1)           # body text
_GRAY = Color(0.415, 0.415, 0.415)     # footer-style gray (not used in body)
# _TABLE_BG = Color(0.918, 0.925, 0.929) # light gray table background
_TABLE_BG = None

# Hormone bullet colors (from demo drawings)
_C_FSH = Color(0.929, 0.584, 0.071)   # amber
_C_E3G = Color(0.063, 0.620, 0.435)   # green
_C_LH  = Color(0.534, 0.158, 0.886)   # purple
_C_PDG = Color(0.097, 0.537, 0.738)   # blue

# ── Static content (text exactly from demo) ──────────────────────────────────
_Q1_BULLETS = [
    (_C_FSH, "FSH starts the cycle.",
     " Right after your period, FSH rises to recruit and mature ovarian follicles."),
    (_C_E3G, "E3G (estrogen) takes over.",
     " As the dominant follicle grows, it produces more estrogen, so E3G climbs"
     " steadily through the follicular phase. Rising E3G marks High Fertility —"
     " the start of your fertile window."),
    (_C_LH,  "LH triggers ovulation.",
     " Rising estrogen causes a sharp LH surge, which releases the egg from the"
     " follicle within 24–36 hours. This is Peak Fertility."),
    (_C_PDG, "PdG (urine metabolite of progesterone) confirms ovulation.",
     " After the egg is released, the empty follicle produces progesterone. PdG"
     " rises in your urine and stays elevated through the luteal phase — biological"
     " proof that ovulation happened. BBT also rises ~0.5°F - 1°F as a secondary"
     " confirmation."),
    (None, "Cycle resets.",
     " If pregnancy doesn’t occur, hormones drop and your next cycle begins."),
]

_Q2_TABLE = {
    "headers": ["Hormone", "Baseline", "Around Peak / Ovulation",
                "After Ovulation (Luteal)"],
    "rows": [
        (_C_E3G, "E3G",  "20-80 ng/ml",    "100-600 ng/ml", "80-300 ng/ml"),
        (_C_LH,  "LH",   "0-5 mIU/ml",     "10-50 mIU/ml",  "–"),
        (_C_PDG, "PdG",  "0-3 ug/ml",      "–",         "6-40 ug/ml"),
        (_C_FSH, "FSH",  "0-10 mIU/ml",    "Up to 25 mIU/ml", "–"),
    ],
    "notes": [
        "These ranges are guidelines and not always necessary for successful"
        " conception. Individual baselines vary; please consult your doctor for"
        " a clinical diagnosis.",
        "Blood values of FSH are expected to be 7–12 times higher than Inito’s"
        " urine-based measurements.",
    ],
}

_Q3_TITLE = "How does Inito identify “Peak Fertility”?"
_Q3_BODY = (
    "Inito identifies Peak Fertility (Purple band) at the onset of the LH surge."
    " Ovulation occurs approximately 24-36 hours after your LH rise or 8-20 hours"
    " from your LH peak. Detecting the slightest rise in LH helps identify the"
    " fertile window early on and enables timed intercourse during the right six"
    " days. You may see your LH rise further after your Peak Fertility day in some"
    " cases, that is a plateau-type or a gradual LH surge. However, your Peak"
    " Fertility will still be marked on the day your LH started rising."
)

_Q4_TITLE = "How does Inito “Confirm” Ovulation?"
_Q4_BODY = (
    "Inito Confirms Ovulation (Blue band) when PdG"
    "(urine metabolite of progesterone) shows a sustained, consistent"
    " rise across at least 3 data points. Because urinary metabolite"
    " concentrations fluctuate day-to-day, a single elevated reading is not"
    " sufficient evidence of ovulation; a consistent rising pattern — typically"
    " 3–4 days post-Peak — reflects luteal-phase progesterone production" 
    "(measured as PdG in urine by Inito) and confirms that an egg was released."
    " That is why confirmation may appear several days after Peak Fertility, even" 
    " when ovulation has already occurred."
)

_Q5_TITLE = "What does Basal Body Temperature (BBT) tell me?"
_Q5_INTRO = (
    "BBT (Grey line) is a secondary marker that confirms ovulation has passed."
    " It is reactive, not predictive, and should be interpreted as a general trend"
    " alongside your hormones."
)
_Q5_BULLETS = [
    ("Correlation:",
     " After ovulation, rising PdG (Blue line) typically causes a temperature"
     " shift of 0.5°F – 1.0°F."),
    ("Limitations:",
     " BBT is sensitive to “noise” from external factors like sleep,"
     " alcohol, or illness."),
    ("Pro-Tip:",
     " For accuracy, always take your temperature immediately upon waking at the"
     " same time every morning."),
]

# ── Layout constants (all in ReportLab points, derived from demo) ─────────────
_BODY_SIZE   = 10    # pt — body text (matches demo size=10)
_TITLE_SIZE  = 10    # pt — question title (same size, but bold + underlined)
_LINE_H      = 14.0  # leading between lines
_CARD_PAD_X  = 16.0  # horizontal padding inside card (card_x + 16 = text_x)
_CARD_PAD_TOP = 20.0 # vertical gap: card top → title baseline
_CARD_GAP    =  2.0  # vertical gap between adjacent cards

# Table column x positions (portrait, PyMuPDF coords, same in RL)
_P_TABLE_COL_X = [64.0, 190.0, 318.0, 455.0]
_L_TABLE_COL_X = None   # computed dynamically for landscape (proportional)

_DOT_SIZE = 7.0   # colored bullet square size (from demo: 7x7 rects)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _wrap(c: rl_canvas.Canvas, text: str, font: str, size: float,
          max_w: float) -> list[str]:
    """Word-wrap text, returning list of lines."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        if c.stringWidth(test, font, size) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _draw_text_block(c: rl_canvas.Canvas, text: str, x: float, y: float,
                     max_w: float, font: str = FONT_REGULAR,
                     size: float = _BODY_SIZE,
                     line_h: float = _LINE_H) -> float:
    """Draw wrapped text block. Returns total height consumed."""
    c.setFont(font, size)
    c.setFillColor(_DARK)
    lines = _wrap(c, text, font, size, max_w)
    for line in lines:
        c.drawString(x, y, line)
        y -= line_h
    return len(lines) * line_h


def _draw_card(c: rl_canvas.Canvas, card_x: float, card_y_bottom: float,
               card_w: float, card_h: float):
    """Draw a white card rect."""
    c.setFillColor(_WHITE)
    c.rect(card_x, card_y_bottom, card_w, card_h, fill=1, stroke=0)


def _draw_question_title(c: rl_canvas.Canvas, title: str, x: float, y: float,
                          max_w: float) -> float:
    """Draw bold underlined question title. Returns height consumed."""
    c.setFont(FONT_BOLD, _TITLE_SIZE)
    c.setFillColor(_DARK)
    lines = _wrap(c, title, FONT_BOLD, _TITLE_SIZE, max_w)
    for i, line in enumerate(lines):
        lw = c.stringWidth(line, FONT_BOLD, _TITLE_SIZE)
        c.drawString(x, y, line)
        c.setStrokeColor(_DARK)
        c.setLineWidth(0.5)
        c.line(x, y - 1.5, x + lw, y - 1.5)
        y -= _LINE_H
    return len(lines) * _LINE_H


def _draw_q1_content(c: rl_canvas.Canvas, x: float, y: float,
                     max_w: float) -> float:
    """Draw Q1 bullet blocks. Returns height consumed (text only, not image)."""
    consumed = 0.0
    bullet_x = x
    text_x   = x + _DOT_SIZE + 5
    text_max = max_w - (_DOT_SIZE + 5)

    for color, bold_part, regular_part in _Q1_BULLETS:
        # Colored square bullet
        if color is not None:
            sq_y = y  # bottom of 7pt square at baseline → top at y+7, centred at cap-height
            c.setFillColor(color)
            c.rect(bullet_x, sq_y, _DOT_SIZE, _DOT_SIZE, fill=1, stroke=0)

        # Measure and draw bold part using its actual (bold) width
        c.setFont(FONT_BOLD, _BODY_SIZE)
        c.setFillColor(_DARK)
        bw = c.stringWidth(bold_part, FONT_BOLD, _BODY_SIZE)
        c.drawString(text_x, y, bold_part)

        # Fit as much of regular_part as possible on the remainder of line 1
        remaining_first = text_max - bw
        reg_words = regular_part.split()
        c.setFont(FONT_REGULAR, _BODY_SIZE)

        first_line_words: list[str] = []
        rest_words: list[str] = []
        on_first = True
        cur = ""
        for w in reg_words:
            test = (cur + " " + w).strip() if cur else w
            limit = remaining_first if on_first else text_max
            if c.stringWidth(test, FONT_REGULAR, _BODY_SIZE) <= limit:
                cur = test
            else:
                if on_first:
                    first_line_words = cur.split() if cur else []
                    on_first = False
                    cur = w
                else:
                    rest_words.append(cur)
                    cur = w
        if cur:
            if on_first:
                first_line_words = cur.split()
            else:
                rest_words.append(cur)

        # Draw first-line regular continuation (with leading space after bold)
        if first_line_words:
            c.drawString(text_x + bw, y, " " + " ".join(first_line_words))
        y -= _LINE_H
        consumed += _LINE_H

        # Wrap and draw continuation lines at full text_max, all at text_x
        if rest_words:
            cont_lines: list[str] = []
            cur = ""
            for w in rest_words:
                test = (cur + " " + w).strip() if cur else w
                if c.stringWidth(test, FONT_REGULAR, _BODY_SIZE) <= text_max:
                    cur = test
                else:
                    if cur:
                        cont_lines.append(cur)
                    cur = w
            if cur:
                cont_lines.append(cur)
            for line in cont_lines:
                c.drawString(text_x, y, line)
                y -= _LINE_H
                consumed += _LINE_H

        y -= 4  # gap between bullets
        consumed += 4

    return consumed


def _draw_q2_table(c: rl_canvas.Canvas, card_x: float, y: float,
                   content_w: float, col_x_offsets: list) -> float:
    """Draw FAQ hormone reference table."""
    fs       = 10
    line_h   = 13.0   # leading between wrapped header lines
    header_h = 44.0   # tall enough for two-line wrapped headers
    row_h    = 34.0
    pad      = 10.0   # left padding inside each column
    rows     = _Q2_TABLE["rows"]
    total_h  = header_h + row_h * len(rows)

    tbl_left   = card_x + 15.5
    tbl_w      = content_w - 31.0
    tbl_top    = y
    tbl_bottom = y - total_h

    # ── Vertical divider x positions ──────────────────────
    v_pos = [
        tbl_left,
        col_x_offsets[1] - 15,
        col_x_offsets[2] - 15,
        col_x_offsets[3] - 15,
        tbl_left + tbl_w,
    ]

    # ── Consistent content-start x for each column ────────
    # Col 0: pad after the dot (dot radius 3 + gap 4 = 7 → text at col_left + pad + 10)
    dot_cx     = v_pos[0] + pad + 3          # dot centre x
    col_text_x = [
        v_pos[0] + pad + 10,                 # col 0: after dot
        v_pos[1] + pad,
        v_pos[2] + pad,
        v_pos[3] + pad,
    ]

    # ── Grid lines ─────────────────────────────────────────
    grid = Color(0.86, 0.86, 0.86)
    c.setStrokeColor(grid)
    c.setLineWidth(0.6)

    cur_y = tbl_top
    c.line(tbl_left, cur_y, tbl_left + tbl_w, cur_y)
    cur_y -= header_h
    c.line(tbl_left, cur_y, tbl_left + tbl_w, cur_y)
    for _ in rows:
        cur_y -= row_h
        c.line(tbl_left, cur_y, tbl_left + tbl_w, cur_y)
    for vx in v_pos:
        c.line(vx, tbl_bottom, vx, tbl_top)

    # ── Headers — wrapped, vertically centred in header band ──
    c.setFont(FONT_REGULAR, fs)
    c.setFillColor(_DARK)

    for i, hdr in enumerate(_Q2_TABLE["headers"]):
        tx   = col_text_x[i]
        col_w = v_pos[i + 1] - tx - 4
        lines = _wrap(c, hdr, FONT_REGULAR, fs, col_w)
        n     = len(lines)
        # Block height: ascender(7) + (n-1)*line_h + descender(2)
        block_h = 7 + (n - 1) * line_h + 2
        # First baseline so block is centred in header_h
        first_y = tbl_top - (header_h - block_h) / 2 - 7
        for li, line in enumerate(lines):
            c.drawString(tx, first_y - li * line_h, line)

    # ── Data rows — vertically centred in each row band ───
    row_top = tbl_top - header_h
    for dot_color, hormone, *vals in rows:
        # Baseline centred in the row band (cap height ~7pt, descender ~2pt)
        baseline = row_top - (row_h - 7 - 2) / 2 - 7

        # Dot (vertically centred with text)
        c.setFillColor(dot_color)
        c.circle(dot_cx, baseline + 3, 3, fill=1, stroke=0)

        # Hormone name
        c.setFont(FONT_REGULAR, fs)
        c.setFillColor(_DARK)
        c.drawString(col_text_x[0], baseline, hormone)

        # Values in columns 1-3
        for i, val in enumerate(vals):
            c.drawString(col_text_x[i + 1], baseline, val)

        row_top -= row_h

    return total_h

def _draw_q5_bullets(c: rl_canvas.Canvas, x: float, y: float,
                     max_w: float) -> float:
    """Draw Q5 sub-bullets with bold label + regular text. Returns height."""
    consumed = 0.0
    indent_x = x + 12  # bullet indent
    text_x = indent_x + 8

    for bold_label, regular_text in _Q5_BULLETS:
        # Small filled circle bullet
        c.setFillColor(_DARK)
        c.circle(indent_x - 4, y + 3, 1.8, fill=1, stroke=0)

        # Bold label + regular text on same line, wrapping as needed
        full = bold_label + regular_text
        text_max = max_w - (text_x - x)
        lines = _wrap(c, full, FONT_REGULAR, _BODY_SIZE, text_max)
        bold_w = c.stringWidth(bold_label, FONT_BOLD, _BODY_SIZE)

        if lines:
            c.setFont(FONT_BOLD, _BODY_SIZE)
            c.setFillColor(_DARK)
            c.drawString(text_x, y, bold_label)
            after = lines[0][len(bold_label):]
            if after:
                c.setFont(FONT_REGULAR, _BODY_SIZE)
                c.drawString(text_x + bold_w, y, after)
            y -= _LINE_H
            consumed += _LINE_H
            c.setFont(FONT_REGULAR, _BODY_SIZE)
            for line in lines[1:]:
                c.drawString(text_x, y, line)
                y -= _LINE_H
                consumed += _LINE_H

        y -= 4
        consumed += 4

    return consumed


# ── Page-drawing helpers ───────────────────────────────────────────────────────

# ── Portrait layout (2 pages) ─────────────────────────────────────────────────
# Positions from demo_FAQ_portrait_page*.pdf analysis

def _render_portrait_page1(c: rl_canvas.Canvas, page_w: float, page_h: float,
                            page_tracker, orientation: str):
    """Q1 (with image) + Q2 (table)."""
    cw = CONTENT_W_PORTRAIT   # 547pt

    # ── Q1 card: Rect(24, 66, 571, 492) in PyMuPDF → RL y_bot=350, h=426
    card_h1 = 426.0
    card_y1_bot = page_h - 492.0      # = 350
    _draw_card(c, MARGIN, card_y1_bot, cw, card_h1)

    # Q1 title at PyMuPDF y=86 → RL=756, x=40
    text_x = 40.0
    y = page_h - 86.0                 # 756
    text_max = 571.0 - text_x
    h = _draw_question_title(c, "How do my hormones behave during a typical cycle?",
                              text_x, y, text_max)
    y -= h + 10

    # Intro sentence
    intro = ("Your hormones rise and fall in a specific sequence to make"
             " ovulation possible:")
    h = _draw_text_block(c, intro, text_x, y, text_max)
    y -= h + 6

    # Colored bullet list
    y_before_bullets = y
    h = _draw_q1_content(c, text_x, y, text_max)
    y -= h + 6

    # Q1 image — centered in content area below bullet text
    if os.path.exists(Q1_IMAGE_PATH):
        img_w = 434.7
        img_h = 194.9
        img_x = MARGIN + (cw - img_w) / 2
        img_y = card_y1_bot + 2        # RL y-bottom of image (just above card bottom)
        c.drawImage(Q1_IMAGE_PATH, img_x, img_y, width=img_w, height=img_h,
                    preserveAspectRatio=True, mask="auto")

    # ── Q2 card: Rect(24, 494, 571, 770) in PyMuPDF → RL y_bot=72, h=276
    card_h2 = 276.0
    card_y2_bot = page_h - 770.0      # = 72
    _draw_card(c, MARGIN, card_y2_bot, cw, card_h2)

    # Q2 title at PyMuPDF y=514 → RL=328, x=40
    y2 = page_h - 514.0               # 328
    text_max2 = 571.0 - text_x
    h = _draw_question_title(c,
        "What are the ideal reference ranges for these hormones?",
        text_x, y2, text_max2)
    y2 -= h + 14

    # Table (column x positions from demo)
    col_x = _P_TABLE_COL_X           # [64, 189, 318, 447]
    table_h = _draw_q2_table(c, MARGIN, y2, cw, col_x)

# add spacing after table
    gap_after_table = 16  # adjust as needed (12–24 looks good)

    note_y = y2 - table_h - gap_after_table
    c.setFont(FONT_REGULAR, 8)
    c.setFillColor(Color(0.4, 0.4, 0.4))
    note_x = 52.0
    note_max = 519.0 - note_x
    for note in _Q2_TABLE["notes"]:
        lines = _wrap(c, "– " + note, FONT_REGULAR, 8, note_max)
        for line in lines:
            c.drawString(note_x, note_y, line)
            note_y -= 11
        note_y -= 2


def _render_portrait_page2(c: rl_canvas.Canvas, page_w: float, page_h: float,
                            page_tracker, orientation: str):
    """Q3, Q4, Q5 — each in its own card."""
    cw = CONTENT_W_PORTRAIT
    text_x = 40.0
    text_max = 571.0 - text_x

    # ── Q3 card: Rect(24, 70.25, 571, 173.25) → RL y_bot=668.75, h=103
    _draw_card(c, MARGIN, page_h - 173.25, cw, 103.0)
    y = page_h - 90.2
    h = _draw_question_title(c, _Q3_TITLE, text_x, y, text_max)
    y -= h + 10
    _draw_text_block(c, _Q3_BODY, text_x, y, text_max)

    # ── Q4 card: Rect(24, 175.25, 571, 306.25) → RL y_bot=535.75, h=131
    _draw_card(c, MARGIN, page_h - 306.25, cw, 131.0)
    y = page_h - 195.2
    h = _draw_question_title(c, _Q4_TITLE, text_x, y, text_max)
    y -= h + 10
    _draw_text_block(c, _Q4_BODY, text_x, y, text_max)

    # ── Q5 card: Rect(24, 308.25, 571, 439.25) → RL y_bot=402.75, h=131
    _draw_card(c, MARGIN, page_h - 439.25, cw, 131.0)
    y = page_h - 328.2
    h = _draw_question_title(c, _Q5_TITLE, text_x, y, text_max)
    y -= h + 10
    h = _draw_text_block(c, _Q5_INTRO, text_x, y, text_max)
    y -= h + 6
    _draw_q5_bullets(c, text_x, y, text_max)


# ── Landscape layout (3 pages) ────────────────────────────────────────────────

def _render_landscape_page1(c: rl_canvas.Canvas, page_w: float, page_h: float):
    """Q1 only with large image."""
    cw = CONTENT_W_LANDSCAPE   # 794pt
    # Q1 card: Rect(24, 58, 818, 531) → RL y_bot=64, h=473
    _draw_card(c, MARGIN, page_h - 531.0, cw, 473.0)

    text_x = 40.0
    text_max = 818.0 - text_x
    y = page_h - 78.0          # RL_y from demo

    h = _draw_question_title(
        c, "How do my hormones behave during a typical cycle?", text_x, y, text_max)
    y -= h + 10

    intro = ("Your hormones rise and fall in a specific sequence to make"
             " ovulation possible:")
    h = _draw_text_block(c, intro, text_x, y, text_max)
    y -= h + 6

    _draw_q1_content(c, text_x, y, text_max)

    # Image — centered, below text
    if os.path.exists(Q1_IMAGE_PATH):
        img_w = 568.9
        img_h = 255.0
        img_x = MARGIN + (cw - img_w) / 2
        img_y = page_h - 519.0   # RL_y bottom from demo (= 595-519=76)
        c.drawImage(Q1_IMAGE_PATH, img_x, img_y, width=img_w, height=img_h,
                    preserveAspectRatio=True, mask="auto")


def _render_landscape_page2(c: rl_canvas.Canvas, page_w: float, page_h: float):
    """Q2 (table) + Q3 + Q4."""
    cw = CONTENT_W_LANDSCAPE
    text_x = 40.0
    text_max = 818.0 - text_x

    # Q2 card: Rect(24, 58, 818, 320) → RL y_bot=275, h=262
    _draw_card(c, MARGIN, page_h - 320.0, cw, 262.0)
    y2 = page_h - 78.0
    h = _draw_question_title(
        c, "What are the ideal reference ranges for these hormones?",
        text_x, y2, text_max)
    y2 -= h + 14

    # Landscape table columns — proportionally scaled from portrait
    scale = cw / CONTENT_W_PORTRAIT
    col_x_ls = [x * scale + MARGIN * (1 - scale) for x in _P_TABLE_COL_X]
    # Snap first col to text_x offset
    col_x_ls = [64.0, 220.0, 410.0, 620.0]
    table_h = _draw_q2_table(c, MARGIN, y2, cw, col_x_ls)
    note_y = y2 - table_h - 18
    c.setFont(FONT_REGULAR, 8)
    c.setFillColor(Color(0.4, 0.4, 0.4))
    note_x = 52.0
    note_max = 818.0 - note_x
    for note in _Q2_TABLE["notes"]:
        lines = _wrap(c, "– " + note, FONT_REGULAR, 8, note_max)
        for line in lines:
            c.drawString(note_x, note_y, line)
            note_y -= 11
        note_y -= 2

    # Q3 card: Rect(24, 322, 818, 397) → RL y_bot=198, h=75
    _draw_card(c, MARGIN, page_h - 397.0, cw, 75.0)
    y3 = page_h - 340.0
    h = _draw_question_title(c, _Q3_TITLE, text_x, y3, text_max)
    y3 -= h + 8
    _draw_text_block(c, _Q3_BODY, text_x, y3, text_max)

    # Q4 card: Rect(24, 399, 818, 502) → RL y_bot=93, h=103
    _draw_card(c, MARGIN, page_h - 502.0, cw, 103.0)
    y4 = page_h - 417.0
    h = _draw_question_title(c, _Q4_TITLE, text_x, y4, text_max)
    y4 -= h + 8
    _draw_text_block(c, _Q4_BODY, text_x, y4, text_max)


def _render_landscape_page3(c: rl_canvas.Canvas, page_w: float, page_h: float):
    """Q5 only."""
    cw = CONTENT_W_LANDSCAPE
    text_x = 40.0
    text_max = 818.0 - text_x

    # Q5 card: Rect(24, 58, 818, 175) → RL y_bot=420, h=117
    _draw_card(c, MARGIN, page_h - 175.0, cw, 117.0)
    y = page_h - 78.0
    h = _draw_question_title(c, _Q5_TITLE, text_x, y, text_max)
    y -= h + 10
    h = _draw_text_block(c, _Q5_INTRO, text_x, y, text_max)
    y -= h + 6
    _draw_q5_bullets(c, text_x, y, text_max)


# ── Public entry point ─────────────────────────────────────────────────────────

def render_faq(
    c: rl_canvas.Canvas,
    orientation: OrientationResult,
    page_tracker: "PageTracker",
) -> None:
    from ..pdf_builder import PageTracker

    mode = orientation.mode

    if mode == PORTRAIT:
        page_w, page_h = A4_PORTRAIT

        # Page 1: Q1 + Q2
        page_tracker.new_page(c, mode, SECTION_NAME)
        _render_portrait_page1(c, page_w, page_h, page_tracker, mode)

        # Page 2: Q3 + Q4 + Q5
        page_tracker.new_page(c, mode, SECTION_NAME)
        _render_portrait_page2(c, page_w, page_h, page_tracker, mode)

    else:
        page_w, page_h = A4_LANDSCAPE

        # Page 1: Q1
        page_tracker.new_page(c, mode, SECTION_NAME)
        _render_landscape_page1(c, page_w, page_h)

        # Page 2: Q2 + Q3 + Q4
        page_tracker.new_page(c, mode, SECTION_NAME)
        _render_landscape_page2(c, page_w, page_h)

        # Page 3: Q5
        page_tracker.new_page(c, mode, SECTION_NAME)
        _render_landscape_page3(c, page_w, page_h)
