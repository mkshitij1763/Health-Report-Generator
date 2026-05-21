"""Section 0b — Table of Contents page."""

from __future__ import annotations
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.colors import Color

from ..constants import A4_PORTRAIT, A4_LANDSCAPE, PORTRAIT

# Exact section names as they appear in the TOC (must match section_page_ranges keys)
TOC_SECTIONS = [
    "Cycle overview",
    "Cycles Comparison",
    "Daily Hormone Values",
    "Daily Symptom Logs",
    "FAQ",
    "Useful articles",
]

# Positions derived from demo PDF analysis (PyMuPDF coords → ReportLab)
# Portrait (page_h=842): title at RL_y=557, entries at RL_y=525 with 24pt gap
# Landscape (page_h=595): title at RL_y=369.5, entries at RL_y=337.5 with 24pt gap
_P = {
    "bg": (0.98, 0.98, 0.98),
    "title_x": 177.0,
    "title_y": 557.0,
    "entry_x": 188.0,
    "first_entry_y": 525.0,
}
_L = {
    "bg": (1.0, 1.0, 1.0),
    "title_x": 303.0,
    "title_y": 369.5,
    "entry_x": 314.0,
    "first_entry_y": 337.5,
}

_ENTRY_GAP = 24.0   # vertical spacing between entries (from demo)
_TITLE_SIZE = 16    # pt — matches demo (size=16.0 for "Table of contents")
_ENTRY_SIZE = 14    # pt — matches demo (size=14.0 for entries)
_DARK = Color(0.1, 0.1, 0.1)


def render_toc(
    c: rl_canvas.Canvas,
    orientation: str,
    section_page_ranges: dict[str, tuple[int, int]],
    page_num: int,
    total_pages: int,
) -> None:
    """Draw the TOC page matching the demo exactly."""
    if orientation == PORTRAIT:
        page_w, page_h = A4_PORTRAIT
        cfg = _P
    else:
        page_w, page_h = A4_LANDSCAPE
        cfg = _L

    # "Table of contents" title — bold, dark
    c.setFont("Helvetica-Bold", _TITLE_SIZE)
    c.setFillColor(_DARK)
    c.drawString(cfg["title_x"], cfg["title_y"], "Table of contents")

    # Build list of only visible sections (hidden sections have start_p == 0)
    visible = [
        (name, section_page_ranges.get(name, (0, 0)))
        for name in TOC_SECTIONS
        if section_page_ranges.get(name, (0, 0))[0] != 0
    ]

    # Entries — only visible sections, so y advances exactly once per entry
    y = cfg["first_entry_y"]
    for section_name, (start_p, end_p) in visible:
        # Page range string with em dash (—)
        if start_p == end_p:
            page_str = f"p.{start_p}"
        else:
            page_str = f"p.{start_p}—{end_p}"

        # Small filled bullet circle (matches the "·" bullet in demo)
        c.setFillColor(_DARK)
        c.circle(cfg["entry_x"] - 10, y + 3.5, 2.2, fill=1, stroke=0)

        # Section name (underlined to indicate hyperlink)
        c.setFont("Helvetica", _ENTRY_SIZE)
        c.setFillColor(_DARK)
        name_w = c.stringWidth(section_name, "Helvetica", _ENTRY_SIZE)
        c.drawString(cfg["entry_x"], y, section_name)
        # Underline
        c.setStrokeColor(_DARK)
        c.setLineWidth(0.5)
        c.line(cfg["entry_x"], y - 1.5, cfg["entry_x"] + name_w, y - 1.5)

        # Page range — two spaces gap then page string (not underlined)
        gap_w = c.stringWidth("  ", "Helvetica", _ENTRY_SIZE)
        c.drawString(cfg["entry_x"] + name_w + gap_w, y, page_str)

        # PDF hyperlink anchor — must match bookmarkPage names in pdf_builder
        section_idx = TOC_SECTIONS.index(section_name) + 1
        c.linkAbsolute(
            section_name,
            f"section_{section_idx}",
            Rect=(cfg["entry_x"] - 14, y - 4,
                  cfg["entry_x"] + name_w + gap_w + 60, y + _ENTRY_SIZE),
        )

        y -= _ENTRY_GAP
