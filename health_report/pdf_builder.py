"""
PDF Orchestrator — assembles all sections into a single PDF using a two-pass strategy.
Pass 1: Render all sections to measure page counts per section.
Pass 2: Re-render to a real file with correct page numbers in footers and TOC hyperlinks.
"""

from __future__ import annotations
import io
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.pagesizes import A4

from .models import ReportInput
from .orientation import compute_orientation
from .page_shell import draw_page_chrome
from .constants import (
    A4_PORTRAIT, A4_LANDSCAPE,
    PORTRAIT, LANDSCAPE,
)
from .sections.cover import render_cover
from .sections.toc import render_toc, TOC_SECTIONS
from .sections.cycle_overview import render_cycle_overview
from .sections.cycle_comparison import render_cycle_comparison
from .sections.hormone_values import render_hormone_values
from .sections.symptom_logs import render_symptom_logs
from .sections.faq import render_faq
from .sections.articles import render_articles


class PageTracker:
    """
    Tracks page count and section boundaries.
    Handles new_page calls by calling showPage + draw_page_chrome.
    """

    def __init__(self, c: rl_canvas.Canvas, total_pages: int = 999,
                 orientation_mode: str = PORTRAIT):
        self.c = c
        self.current_page = 0
        self.total_pages = total_pages
        self.section_start_pages: dict[str, int] = {}
        self.section_end_pages: dict[str, int] = {}
        self._current_section = "Health Report"
        self._orientation_mode = orientation_mode

    def new_page(self, c: rl_canvas.Canvas, orientation: str, section_name: str) -> None:
        """Finalise previous page and start a new one."""
        from reportlab.lib.colors import Color as _Color
        if self.current_page > 0:
            c.showPage()

        self.current_page += 1
        self._current_section = section_name
        self._orientation_mode = orientation

        if orientation == PORTRAIT:
            page_w, page_h = A4_PORTRAIT
        else:
            page_w, page_h = A4_LANDSCAPE

        c.setPageSize((page_w, page_h))

        # Page background: white for all orientations
        c.setFillColor(_Color(1, 1, 1))
        c.rect(0, 0, page_w, page_h, fill=1, stroke=0)

        # Record section start page and place bookmark — only on first page of each section
        if section_name not in self.section_start_pages:
            self.section_start_pages[section_name] = self.current_page
            c.bookmarkPage(f"section_{_section_index(section_name)}")

        # Draw chrome on top of background
        draw_page_chrome(c, orientation, section_name, self.current_page, self.total_pages)

    def finish(self) -> None:
        """Record section end pages. Call after all sections are rendered."""
        for name in TOC_SECTIONS:
            if name in self.section_start_pages:
                self.section_end_pages[name] = self.current_page


def _section_index(section_name: str) -> int:
    mapping = {
        "Cycle overview": 1,
        "Cycles Comparison": 2,
        "Daily Hormone Values": 3,
        "Daily Symptom Logs": 4,
        "FAQ": 5,
        "Useful articles": 6,
    }
    return mapping.get(section_name, 0)


def _has_symptom_content(report: ReportInput) -> bool:
    """Return True if any cycle has non-sex symptom data."""
    return any(c.has_non_sex_symptoms() for c in report.cycles)


def _render_all(c: rl_canvas.Canvas, report: ReportInput,
                include_s4: bool, total_pages: int,
                treat_low_as_gap: bool = False) -> PageTracker:
    """Render all sections onto canvas c. Returns tracker with section page info."""
    orientation = compute_orientation(report.cycles, include_s4=include_s4)
    tracker = PageTracker(c, total_pages=total_pages, orientation_mode=orientation.mode)

    years = {cy.start_date[:4] for cy in report.cycles}
    multi_year = len(years) > 1

    user = report.user
    user_name = user.name or ""
    generated_date = user.generated_date or ""

    # --- Cover page ---
    tracker.new_page(c, orientation.mode, "Health Report")
    render_cover(c, orientation.mode, user_name, generated_date)

    # --- TOC placeholder (filled in pass 2) ---
    tracker.new_page(c, orientation.mode, "Health report")
    # TOC content is drawn in pass 2 when we know page ranges
    render_toc(c, orientation.mode,
               {s: (0, 0) for s in TOC_SECTIONS},  # placeholder
               tracker.current_page, total_pages)

    # --- Section 1: Cycle Overview ---
    render_cycle_overview(c, report.cycles, orientation, tracker,
                          multi_year=multi_year, treat_low_as_gap=treat_low_as_gap)

    # --- Section 2: Cycle Comparison ---
    render_cycle_comparison(c, report.cycles, orientation, tracker, multi_year=multi_year)

    # --- Section 3: Daily Hormone Values ---
    render_hormone_values(c, report.cycles, orientation, tracker, multi_year=multi_year)

    # --- Section 4: Daily Symptom Logs (conditional) ---
    if include_s4:
        render_symptom_logs(c, report.cycles, orientation, tracker, multi_year=multi_year)

    # --- Section 5: FAQ ---
    render_faq(c, orientation, tracker)

    # --- Section 6: Useful Articles ---
    render_articles(c, orientation, tracker)

    tracker.finish()
    return tracker


def build_pdf(report: ReportInput, treat_low_as_gap: bool = False) -> bytes:
    """Two-pass PDF generation. Returns the final PDF as bytes."""
    include_s4 = _has_symptom_content(report)

    # --- Pass 1: Measure page counts ---
    buf1 = io.BytesIO()
    c1 = rl_canvas.Canvas(buf1)
    tracker1 = _render_all(c1, report, include_s4, total_pages=999,
                           treat_low_as_gap=treat_low_as_gap)
    c1.save()
    total_pages = tracker1.current_page

    # Build section page ranges from tracker
    section_ranges: dict[str, tuple[int, int]] = {}
    for name in TOC_SECTIONS:
        if name not in tracker1.section_start_pages:
            section_ranges[name] = (0, 0)  # hidden
        else:
            start = tracker1.section_start_pages[name]
            # End is the page before the next section starts (or last page)
            ends = [tracker1.section_start_pages[n]
                    for n in TOC_SECTIONS
                    if n in tracker1.section_start_pages
                    and tracker1.section_start_pages[n] > start]
            end = (min(ends) - 1) if ends else total_pages
            section_ranges[name] = (start, end)

    # --- Pass 2: Render with correct page numbers and TOC ---
    buf2 = io.BytesIO()
    c2 = rl_canvas.Canvas(buf2)
    orientation = compute_orientation(report.cycles, include_s4=include_s4)

    tracker2 = PageTracker(c2, total_pages=total_pages, orientation_mode=orientation.mode)

    years = {cy.start_date[:4] for cy in report.cycles}
    multi_year = len(years) > 1

    user = report.user
    user_name = user.name or ""
    generated_date = user.generated_date or ""

    # Cover
    tracker2.new_page(c2, orientation.mode, "Health Report")
    render_cover(c2, orientation.mode, user_name, generated_date)

    # TOC with real page ranges
    tracker2.new_page(c2, orientation.mode, "Health report")
    render_toc(c2, orientation.mode, section_ranges,
               tracker2.current_page, total_pages)

    # All sections
    render_cycle_overview(c2, report.cycles, orientation, tracker2,
                          multi_year=multi_year, treat_low_as_gap=treat_low_as_gap)
    render_cycle_comparison(c2, report.cycles, orientation, tracker2, multi_year=multi_year)
    render_hormone_values(c2, report.cycles, orientation, tracker2, multi_year=multi_year)
    if include_s4:
        render_symptom_logs(c2, report.cycles, orientation, tracker2, multi_year=multi_year)
    render_faq(c2, orientation, tracker2)
    render_articles(c2, orientation, tracker2)

    c2.save()
    return buf2.getvalue()
