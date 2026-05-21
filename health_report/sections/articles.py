"""Section 6 — Useful Articles + Inito footer."""

from __future__ import annotations
import os
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color

from ..orientation import OrientationResult
from ..page_shell import draw_page_chrome
from ..constants import (
    A4_PORTRAIT, A4_LANDSCAPE,
    MARGIN, CONTENT_W_PORTRAIT, CONTENT_W_LANDSCAPE,
    FONT_BOLD, FONT_REGULAR,
    FONT_SIZE_SECTION_TITLE, FONT_SIZE_BODY, FONT_SIZE_SMALL,
    COLOR_TEXT_DARK, COLOR_TEXT_GRAY, COLOR_BORDER, COLOR_INITO_PINK,
    PORTRAIT, ARTICLES,
    INITO_WEBSITE_URL, INITO_EMAIL, INITO_SUPPORT_URL, INITO_SOCIAL,
    LOGO_W, LOGO_H,
)

SECTION_NAME = "Useful articles"
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
LOGO_PATH = os.path.join(ASSETS_DIR, "inito_logo.png")
SOCIAL_DIR = os.path.join(ASSETS_DIR, "social_icons")

# Colors derived from demo
_DARK = Color(*[v/255 for v in (26, 26, 26)])     # near-black text
_ICON_BG = Color(0.965, 0.965, 0.965)             # gray social icon background
_ICON_FG = Color(0.067, 0.176, 0.208)             # dark teal icon symbol
_PINK = Color(*[v for v in COLOR_INITO_PINK])
_GRAY = Color(0.415, 0.415, 0.415)
_BORDER = Color(*[v for v in COLOR_BORDER])
_WHITE = Color(1, 1, 1)

_FOOTER_TEXT = (
    "Empowering your fertility journey with science. Inito provides laboratory-grade "
    "integrated hormone tracking to provide clear, actionable insights into your "
    "unique cycle, helping you understand your body's signals with precision and confidence."
)
_SUPPORT_BODY = (
    "Need help interpreting your results or have questions about your Inito tracker? "
    "Our team is here for you."
)

# Social icon size and gap (from demo: 32×32 pt squares, 4pt gap)
_ICON_SIZE = 32.0
_ICON_GAP = 4.0
_ICON_NAMES = ["facebook", "instagram", "youtube", "tiktok"]
_ICON_RIGHT_MARGIN = 16.0   # pt from content right edge


def _color(rgb: tuple) -> Color:
    return Color(rgb[0], rgb[1], rgb[2])


def _wrap(c: rl_canvas.Canvas, text: str, font: str, size: float, max_w: float) -> list[str]:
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


def _draw_article_card(c: rl_canvas.Canvas, article: dict, x: float, y: float,
                       card_w: float, card_h: float, thumb_h: float,
                       title_gap: float) -> None:
    """Draw a single article card. y = card bottom-left in RL coords."""
    thumb_path = os.path.join(ASSETS_DIR, "article_thumbnails", article["thumbnail"])

    # Thumbnail background
    c.setFillColor(_WHITE)
    c.rect(x, y + card_h - thumb_h, card_w, thumb_h, fill=1, stroke=0)

    if os.path.exists(thumb_path):
        c.drawImage(thumb_path, x, y + card_h - thumb_h,
                    width=card_w, height=thumb_h,
                    preserveAspectRatio=True, anchor="c", mask="auto")

    # Title text: starts title_gap below thumbnail bottom
    text_x = x
    text_y = y + card_h - thumb_h - title_gap - 10
    text_max = card_w

    c.setFont(FONT_REGULAR, 10)
    c.setFillColor(_dark())
    lines = _wrap(c, article["title"], FONT_REGULAR, 10, text_max)
    for line in lines[:3]:
        c.drawString(text_x, text_y, line)
        text_y -= 12

    # Hyperlink over whole card
    c.linkURL(article["url"], (x, y, x + card_w, y + card_h))


def _dark() -> Color:
    return Color(0.1, 0.1, 0.1)


def _draw_social_icons(c: rl_canvas.Canvas, ix: float, iy_bottom: float) -> None:
    """Draw 4 social icons (gray squares with dark teal symbol) starting at ix."""

    icon_draw_size = _ICON_SIZE * 0.6   # 40% smaller
    padding = (_ICON_SIZE - icon_draw_size) / 2

    for name in _ICON_NAMES:
        # Gray square background
        c.setFillColor(_ICON_BG)
        c.rect(ix, iy_bottom, _ICON_SIZE, _ICON_SIZE, fill=1, stroke=0)

        icon_path = os.path.join(SOCIAL_DIR, f"{name}.png")

        if os.path.exists(icon_path):
            c.drawImage(
                icon_path,
                ix + padding,
                iy_bottom + padding,
                width=icon_draw_size,
                height=icon_draw_size,
                preserveAspectRatio=True,
                mask="auto",
            )
        else:
            # Fallback: dark teal letter centered in square
            c.setFont(FONT_BOLD, 11)
            c.setFillColor(_ICON_FG)

            ltr = name[0].upper()
            lw = c.stringWidth(ltr, FONT_BOLD, 11)

            c.drawString(
                ix + (_ICON_SIZE - lw) / 2,
                iy_bottom + 10,
                ltr
            )

        c.linkURL(
            INITO_SOCIAL.get(name, INITO_WEBSITE_URL),
            (ix, iy_bottom, ix + _ICON_SIZE, iy_bottom + _ICON_SIZE)
        )

        ix += _ICON_SIZE + _ICON_GAP

def _draw_inito_footer_portrait(c: rl_canvas.Canvas, page_h: float, content_w: float) -> None:
    """
    Draw the Inito branding footer at fixed position (portrait).
    White card: display_y=596-766 → RL y_bot=76, y_top=246.
    """
    card_x = MARGIN
    card_y_bot = 76.0
    card_y_top = 246.0
    card_h = card_y_top - card_y_bot   # 170pt

    # Separator line just above the white card
    c.setStrokeColor(_BORDER)
    c.setLineWidth(0.5)
    c.line(card_x, card_y_top + 2, card_x + content_w, card_y_top + 2)

    # White card
    c.setFillColor(_WHITE)
    c.rect(card_x, card_y_bot, content_w, card_h, fill=1, stroke=0)

    # Logo at x=40, RL_y_top=227 (display_y=615)
    logo_x = 40.0
    logo_rl_top = 227.0

    #Scale up the logo sizes locally
    scale_factor = 1.3  # Change this factor to adjust the size (e.g., 1.5 for 50% larger)
    logo_w = LOGO_W * scale_factor
    logo_h = LOGO_H * scale_factor

    if os.path.exists(LOGO_PATH):
        c.drawImage(LOGO_PATH, logo_x, logo_rl_top - LOGO_H,
                    width=LOGO_W, height=LOGO_H,
                    preserveAspectRatio=True, mask="auto")
        c.linkURL(INITO_WEBSITE_URL, (logo_x, logo_rl_top - LOGO_H, logo_x + LOGO_W, logo_rl_top))
    else:
        c.setFont(FONT_BOLD, 16)
        c.setFillColor(_dark())
        c.drawString(logo_x, logo_rl_top - 14, "inito")
        c.linkURL(INITO_WEBSITE_URL, (logo_x, logo_rl_top - 18, logo_x + 50, logo_rl_top))

    # Social icons right-aligned, RL_y_bottom=202 (display_y=640)
    icon_rl_bot = 202.0
    n = len(_ICON_NAMES)
    icons_w = n * _ICON_SIZE + (n - 1) * _ICON_GAP
    ix = MARGIN + content_w - _ICON_RIGHT_MARGIN - icons_w
    _draw_social_icons(c, ix, icon_rl_bot)

    # Tagline/description at RL_y=181 (display_y=661)
    tagline_y = 181.0
    tagline_x = 40.0
    tagline_max = content_w - (tagline_x - MARGIN)
    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(_GRAY)
    for line in _wrap(c, _FOOTER_TEXT, FONT_REGULAR, 9, tagline_max):
        c.drawString(tagline_x, tagline_y, line)
        tagline_y -= 13

    # Support & Contact at RL_y=130 (display_y=712)
    c.setFont(FONT_BOLD, 9)
    c.setFillColor(_dark())
    c.drawString(40.0, 130.0, "Support & Contact")

    # Support body at RL_y=109 (display_y=733)
    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(_GRAY)
    support_y = 109.0
    for line in _wrap(c, _SUPPORT_BODY, FONT_REGULAR, 9, tagline_max):
        c.drawString(40.0, support_y, line)
        support_y -= 13

    # Email + Help Center on same line at RL_y=92 (display_y=750)
    link_y = 92.0
    c.setFont(FONT_BOLD, 9)
    c.setFillColor(_dark())
    email_str = f"Email: {INITO_EMAIL}"
    c.drawString(40.0, link_y, email_str)
    email_w = c.stringWidth(email_str, FONT_BOLD, 9)
    c.linkURL(f"mailto:{INITO_EMAIL}", (40.0, link_y - 2, 40.0 + email_w, link_y + 9))

    help_str = f"Help Center: {INITO_SUPPORT_URL}"
    c.drawString(152.0, link_y, help_str)
    help_w = c.stringWidth(help_str, FONT_BOLD, 9)
    c.linkURL(INITO_SUPPORT_URL, (152.0, link_y - 2, 152.0 + help_w, link_y + 9))


def _draw_inito_footer_landscape(c: rl_canvas.Canvas, page_h: float, content_w: float) -> None:
    """
    Draw the Inito branding footer at fixed position (landscape).
    White card: display_y=374-531 → RL y_bot=64, y_top=221.
    """
    card_x = MARGIN
    card_y_bot = 64.0
    card_y_top = 221.0
    card_h = card_y_top - card_y_bot   # 157pt

    # Separator line just above white card
    c.setStrokeColor(_BORDER)
    c.setLineWidth(0.5)
    c.line(card_x, card_y_top + 2, card_x + content_w, card_y_top + 2)

    # White card
    c.setFillColor(_WHITE)
    c.rect(card_x, card_y_bot, content_w, card_h, fill=1, stroke=0)

    # Logo at x=40, RL_y_top=202 (display_y=393)
    logo_x = 40.0
    logo_rl_top = 202.0

    # Scale up the logo sizes locally
    scale_factor = 1.3  # Matches the portrait scaling
    logo_w = LOGO_W * scale_factor
    logo_h = LOGO_H * scale_factor

    if os.path.exists(LOGO_PATH):
        c.drawImage(LOGO_PATH, logo_x, logo_rl_top - LOGO_H,
                    width=LOGO_W, height=LOGO_H,
                    preserveAspectRatio=True, mask="auto")
        c.linkURL(INITO_WEBSITE_URL, (logo_x, logo_rl_top - LOGO_H, logo_x + LOGO_W, logo_rl_top))
    else:
        c.setFont(FONT_BOLD, 16)
        c.setFillColor(_dark())
        c.drawString(logo_x, logo_rl_top - 14, "inito")
        c.linkURL(INITO_WEBSITE_URL, (logo_x, logo_rl_top - 18, logo_x + 50, logo_rl_top))

    # Social icons right-aligned, RL_y_bottom=177 (display_y=418)
    icon_rl_bot = 177.0
    n = len(_ICON_NAMES)
    icons_w = n * _ICON_SIZE + (n - 1) * _ICON_GAP
    ix = MARGIN + content_w - _ICON_RIGHT_MARGIN - icons_w
    _draw_social_icons(c, ix, icon_rl_bot)

    # Tagline at RL_y=156 (display_y=439)
    tagline_x = 40.0
    tagline_y = 156.0
    tagline_max = content_w - (tagline_x - MARGIN)
    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(_GRAY)
    for line in _wrap(c, _FOOTER_TEXT, FONT_REGULAR, 9, tagline_max):
        c.drawString(tagline_x, tagline_y, line)
        tagline_y -= 13

    # Support & Contact at RL_y=118 (display_y=477)
    c.setFont(FONT_BOLD, 9)
    c.setFillColor(_dark())
    c.drawString(40.0, 118.0, "Support & Contact")

    # Support body at RL_y=97 (display_y=498)
    c.setFont(FONT_REGULAR, 9)
    c.setFillColor(_GRAY)
    support_y = 97.0
    for line in _wrap(c, _SUPPORT_BODY, FONT_REGULAR, 9, tagline_max):
        c.drawString(40.0, support_y, line)
        support_y -= 13

    # Email + Help Center on same line at RL_y=80 (display_y=515)
    link_y = 80.0
    c.setFont(FONT_BOLD, 9)
    c.setFillColor(_dark())
    email_str = f"Email: {INITO_EMAIL}"
    c.drawString(40.0, link_y, email_str)
    email_w = c.stringWidth(email_str, FONT_BOLD, 9)
    c.linkURL(f"mailto:{INITO_EMAIL}", (40.0, link_y - 2, 40.0 + email_w, link_y + 9))

    help_str = f"Help Center: {INITO_SUPPORT_URL}"
    c.drawString(152.0, link_y, help_str)
    help_w = c.stringWidth(help_str, FONT_BOLD, 9)
    c.linkURL(INITO_SUPPORT_URL, (152.0, link_y - 2, 152.0 + help_w, link_y + 9))


def render_articles(
    c: rl_canvas.Canvas,
    orientation: OrientationResult,
    page_tracker: "PageTracker",
) -> None:
    from ..pdf_builder import PageTracker

    if orientation.mode == PORTRAIT:
        page_w, page_h = A4_PORTRAIT
        content_w = CONTENT_W_PORTRAIT
        content_top = 66
        cols = 3
        card_w = 177.0
        card_h = 152.0
        thumb_h = 119.0
        title_gap = 18.0
        row_gap = 9.0
    else:
        page_w, page_h = A4_LANDSCAPE
        content_w = CONTENT_W_LANDSCAPE
        content_top = 58
        cols = 3
        card_w = 259.0
        card_h = 155.0
        thumb_h = 115.0
        title_gap = 8.0
        row_gap = 9.0

    card_gap = (content_w - cols * card_w) / (cols - 1)

    page_tracker.new_page(c, orientation.mode, SECTION_NAME)

    # Article grid — starts at content top (no section title in content area)
    y_top = page_h - content_top      # RL y of content area top
    rows = 2

    for row in range(rows):
        for col in range(cols):
            idx = row * cols + col
            if idx >= len(ARTICLES):
                break
            article = ARTICLES[idx]
            ax = MARGIN + col * (card_w + card_gap)
            # Row 0 card top = y_top; row 1 card top = y_top - card_h - row_gap
            card_top = y_top - row * (card_h + row_gap)
            ay = card_top - card_h  # card bottom (RL)
            _draw_article_card(c, article, ax, ay, card_w, card_h, thumb_h, title_gap)

    # Inito footer at fixed position from bottom
    if orientation.mode == PORTRAIT:
        _draw_inito_footer_portrait(c, page_h, content_w)
    else:
        _draw_inito_footer_landscape(c, page_h, content_w)
