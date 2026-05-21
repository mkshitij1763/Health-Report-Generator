"""
Draws the standard header and footer on every PDF page.
"""

from __future__ import annotations
import os
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color

from .constants import (
    MARGIN, LOGO_W, LOGO_H,
    HEADER_Y_FROM_TOP, HEADER_H,
    FOOTER_H,
    FOOTER_Y_FROM_TOP_PORTRAIT, FOOTER_Y_FROM_TOP_LANDSCAPE,
    CONTENT_W_PORTRAIT, CONTENT_W_LANDSCAPE,
    A4_PORTRAIT, A4_LANDSCAPE,
    FONT_REGULAR, FONT_BOLD,
    FONT_SIZE_SMALL, FONT_SIZE_PAGE_NUM,
    COLOR_TEXT_DARK, COLOR_TEXT_GRAY,
    COLOR_BORDER, DISCLAIMER_TITLE, DISCLAIMER_BODY,
    PORTRAIT, LANDSCAPE,
)

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "assets")
LOGO_PATH = os.path.join(ASSETS_DIR, "inito_header_logo.png")

# Dark teal color for page number box (from demo analysis)
_PAGE_NUM_BOX_COLOR = Color(0.067, 0.176, 0.208)
_PAGE_NUM_TEXT_COLOR = Color(1, 1, 1)
_HEADER_TEXT_COLOR = Color(0.1, 0.1, 0.1)
_FOOTER_TEXT_COLOR = Color(0.415, 0.415, 0.415)


def _color(rgb: tuple) -> Color:
    return Color(rgb[0], rgb[1], rgb[2])


def draw_header(c: rl_canvas.Canvas, orientation: str, section_name: str,
                page_w: float, page_h: float):
    """Draw the top header: section name left (16pt bold), inito logo right."""
    content_w = CONTENT_W_PORTRAIT if orientation == PORTRAIT else CONTENT_W_LANDSCAPE

    # Section name — 16pt bold dark, baseline at page_h - 39
    text_y = page_h - 39.0
    c.setFont(FONT_BOLD, 16)
    c.setFillColor(_HEADER_TEXT_COLOR)
    c.drawString(MARGIN, text_y, section_name)

    # Inito logo (right-aligned)
    logo_x = MARGIN + content_w - LOGO_W
    logo_y = page_h - HEADER_Y_FROM_TOP - LOGO_H - 2
    if os.path.exists(LOGO_PATH):
        c.drawImage(LOGO_PATH, logo_x, logo_y, width=LOGO_W, height=LOGO_H,
                    preserveAspectRatio=True, mask="auto")
    else:
        c.setFont(FONT_BOLD, 16)
        c.setFillColor(_HEADER_TEXT_COLOR)
        c.drawString(logo_x, text_y, "inito")

    # Thin separator line below header
    line_y = page_h - HEADER_Y_FROM_TOP - HEADER_H
    c.setStrokeColor(_color(COLOR_BORDER))
    c.setLineWidth(0.5)
    c.line(MARGIN, line_y, MARGIN + content_w, line_y)


def draw_footer(c: rl_canvas.Canvas, orientation: str, page_num: int,
                total_pages: int, page_w: float, page_h: float):
    """Draw the bottom footer: disclaimer left, dark-box page number right."""
    footer_y_from_top = (FOOTER_Y_FROM_TOP_PORTRAIT if orientation == PORTRAIT
                         else FOOTER_Y_FROM_TOP_LANDSCAPE)
    content_w = CONTENT_W_PORTRAIT if orientation == PORTRAIT else CONTENT_W_LANDSCAPE

    separator_y = page_h - footer_y_from_top
    c.setStrokeColor(_color(COLOR_BORDER))
    c.setLineWidth(0.5)
    c.line(MARGIN, separator_y, MARGIN + content_w, separator_y)

    # Disclaimer — gray (0.415) at 6pt
    title_y = separator_y - 8
    c.setFont(FONT_BOLD, 6)
    c.setFillColor(_FOOTER_TEXT_COLOR)
    c.drawString(MARGIN, title_y, DISCLAIMER_TITLE)

    disclaimer_w = content_w - 50
    body_y = title_y - 9
    c.setFont(FONT_REGULAR, 6)
    _draw_wrapped_text(c, DISCLAIMER_BODY, MARGIN, body_y, disclaimer_w, 6, line_height=8)

    # Page number — dark teal box + white text
    page_str = f"{page_num}/{total_pages}"
    pw = c.stringWidth(page_str, FONT_REGULAR, FONT_SIZE_PAGE_NUM)
    box_x = MARGIN + content_w - pw - 4
    box_y = title_y - 6
    box_h = 8
    box_w = pw + 4

    c.setFillColor(_PAGE_NUM_BOX_COLOR)
    c.rect(box_x, box_y, box_w, box_h, fill=1, stroke=0)

    c.setFont(FONT_REGULAR, FONT_SIZE_PAGE_NUM)
    c.setFillColor(_PAGE_NUM_TEXT_COLOR)
    c.drawString(box_x + 2, box_y + 1.5, page_str)


def _draw_wrapped_text(c: rl_canvas.Canvas, text: str, x: float, y: float,
                       max_width: float, font_size: int, line_height: float = 8):
    """Word-wrap text using current font."""
    words = text.split()
    line = ""
    current_y = y
    for word in words:
        test = (line + " " + word).strip()
        if c.stringWidth(test, FONT_REGULAR, font_size) <= max_width:
            line = test
        else:
            if line:
                c.drawString(x, current_y, line)
                current_y -= line_height
            line = word
    if line:
        c.drawString(x, current_y, line)


def draw_page_chrome(c: rl_canvas.Canvas, orientation: str, section_name: str,
                     page_num: int, total_pages: int):
    """Convenience: draw both header and footer for the current page."""
    if orientation == PORTRAIT:
        page_w, page_h = A4_PORTRAIT
    else:
        page_w, page_h = A4_LANDSCAPE
    draw_header(c, orientation, section_name, page_w, page_h)
    draw_footer(c, orientation, page_num, total_pages, page_w, page_h)
