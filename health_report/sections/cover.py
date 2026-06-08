"""
Section 0a — Cover page.

Matches the Figma demo exactly:
- Full-page bokeh gradient background JPEG
- Inito logo + "Health Report" text as transparent PNG overlay
- Small corner crop marks
- No header/footer chrome
"""

from __future__ import annotations
import os
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color
from reportlab.lib.utils import ImageReader

from ..constants import A4_PORTRAIT, A4_LANDSCAPE, PORTRAIT, FONT_REGULAR

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
BG_PORTRAIT_PATH = os.path.join(ASSETS_DIR, "cover_background.jpg")
BG_LANDSCAPE_PATH = os.path.join(ASSETS_DIR, "cover_background_ls_crop.jpg")
LOGO_PORTRAIT_PATH = os.path.join(ASSETS_DIR, "inito_logo_transparent.png")
LOGO_LANDSCAPE_PATH = os.path.join(ASSETS_DIR, "inito_logo_transparent_ls.png")

# Exact logo placement derived from demo PDF analysis (PyMuPDF clip rects → ReportLab coords)
# Portrait: clip Rect(160, 248, 440, 405) in PyMuPDF (y-from-top) → ReportLab (y-from-bottom)
PORTRAIT_LOGO_X = 160.0
PORTRAIT_LOGO_W = 280.0   # 440 - 160
PORTRAIT_LOGO_H = 157.0   # 405 - 248
PORTRAIT_LOGO_Y = 842.0 - 405.0  # = 437.0  (ReportLab y = page_h - clip_bottom)

# Landscape: clip Rect(283, 240, 560, 405) in PyMuPDF → ReportLab
LANDSCAPE_LOGO_X = 283.0
LANDSCAPE_LOGO_W = 277.0  # 560 - 283
LANDSCAPE_LOGO_H = 165.0  # 405 - 240
LANDSCAPE_LOGO_Y = 595.0 - 405.0  # = 190.0

# Corner crop mark size (from demo PDF: 10x10 black squares at each corner)
MARK_SIZE = 10.0


def _draw_corner_marks(c: rl_canvas.Canvas, page_w: float, page_h: float) -> None:
    """Draw the 4 small corner registration marks."""
    margin = 14.0
    c.setFillColor(Color(0, 0, 0))
    for cx, cy in [
        (margin, margin),                          # bottom-left
        (page_w - margin - MARK_SIZE, margin),     # bottom-right
        (margin, page_h - margin - MARK_SIZE),     # top-left
        (page_w - margin - MARK_SIZE, page_h - margin - MARK_SIZE),  # top-right
    ]:
        c.rect(cx, cy, MARK_SIZE, MARK_SIZE, fill=1, stroke=0)


def render_cover(c: rl_canvas.Canvas, orientation: str,
                 user_name: str = "", generated_date: str = "") -> None:
    """Draw the cover page onto the current canvas page."""
    if orientation == PORTRAIT:
        page_w, page_h = A4_PORTRAIT
        logo_x = PORTRAIT_LOGO_X
        logo_y = PORTRAIT_LOGO_Y
        logo_w = PORTRAIT_LOGO_W
        logo_h = PORTRAIT_LOGO_H
        logo_path = LOGO_PORTRAIT_PATH
        bg_path = BG_PORTRAIT_PATH
    else:
        page_w, page_h = A4_LANDSCAPE
        logo_x = LANDSCAPE_LOGO_X
        logo_y = LANDSCAPE_LOGO_Y
        logo_w = LANDSCAPE_LOGO_W
        logo_h = LANDSCAPE_LOGO_H
        logo_path = LOGO_LANDSCAPE_PATH
        bg_path = BG_LANDSCAPE_PATH

    # 1. Full-page background image
    if os.path.exists(bg_path):
        c.drawImage(
            bg_path,
            0, 0,
            width=page_w,
            height=page_h,
            preserveAspectRatio=False,  # stretch to fill page exactly
            mask="auto",
        )

    # 2. Inito logo + "Health Report" text (transparent PNG overlay)
    if os.path.exists(logo_path):
        c.drawImage(
            logo_path,
            logo_x,
            logo_y,
            width=logo_w,
            height=logo_h,
            mask="auto",  # use alpha channel for transparency
        )

    # 3. Corner crop marks
    _draw_corner_marks(c, page_w, page_h)

    # 4. Report generation date — centred near bottom of page, soft gray
    from datetime import date as _date
    gen_label = f"Report generated  {_date.today().strftime('%B %-d, %Y')}"
    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(Color(0, 0, 0))
    lw = c.stringWidth(gen_label, FONT_REGULAR, 9)
    c.drawString(page_w / 2 - lw / 2, 50, gen_label)
