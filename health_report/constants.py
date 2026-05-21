import os
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Register Resist Sans Text fonts
_FONTS_DIR = os.path.join(os.path.dirname(__file__), "assets", "fonts")
pdfmetrics.registerFont(TTFont("ResistSansText-Regular",        os.path.join(_FONTS_DIR, "ResistSansText-Regular.ttf")))
pdfmetrics.registerFont(TTFont("ResistSansText-Bold",   os.path.join(_FONTS_DIR, "ResistSansText-Bold.ttf")))
pdfmetrics.registerFont(TTFont("ResistSansText-Light",  os.path.join(_FONTS_DIR, "ResistSansText-Light.ttf")))
pdfmetrics.registerFont(TTFont("ResistSansText-Medium", os.path.join(_FONTS_DIR, "ResistSansText-Medium.ttf")))

# --- Page dimensions (A4 in points; ReportLab's base unit IS points) ---
A4_PORTRAIT = (595.28, 841.89)
A4_LANDSCAPE = (841.89, 595.28)

MARGIN = 24.0

# Content widths (page width - 2*margin)
CONTENT_W_PORTRAIT = A4_PORTRAIT[0] - 2 * MARGIN    # ~547 pt
CONTENT_W_LANDSCAPE = A4_LANDSCAPE[0] - 2 * MARGIN  # ~794 pt

# Header / footer y positions (from page TOP, in points)
HEADER_Y_FROM_TOP = 24.0
HEADER_H = 22.0
CONTENT_Y_FROM_TOP_PORTRAIT = 66.0
CONTENT_Y_FROM_TOP_LANDSCAPE = 58.0
FOOTER_Y_FROM_TOP_PORTRAIT = 790.0
FOOTER_Y_FROM_TOP_LANDSCAPE = 543.0
FOOTER_H = 28.0

# Logo dimensions
LOGO_W = 44.0
LOGO_H = 16.5

# --- Orientation thresholds ---
PORTRAIT_MAX_CDS = 33   # < 33 CDs → portrait
LANDSCAPE_MAX_CDS = 48  # >= 48 CDs → chunked landscape

# --- Chart layout ---
CD_WIDTH_PORTRAIT = 16.0   # points per cycle day slot (portrait)
CD_WIDTH_LANDSCAPE = 15.0  # points per cycle day slot (landscape)
CHART_PLOT_H = 176.0       # hormone chart plot area height
CHART_HEADER_H = 24.0      # chart title bar height
CHART_TOTAL_H = CHART_PLOT_H + CHART_HEADER_H  # 200pt

# Cycle overview bar dimensions
BAR_W_NORMAL = 6.0
BAR_W_LONG = 9.0
BAR_H = 24.0
BAR_GAP = 2.0
BAR_ROW_H = 36.0  # bar (24) + label text (10) + spacing

# --- Fertility phase colors (R, G, B) 0-1 scale ---
COLOR_LOW_FERTILITY = (0.94, 0.94, 0.94)
COLOR_HIGH_FERTILITY = (0.87, 0.96, 0.87)
COLOR_PEAK_FERTILITY = (1.0, 0.88, 0.90)
COLOR_OVULATION = (0.95, 0.78, 0.82)
COLOR_PREGNANCY = (1.0, 0.91, 0.95)
COLOR_PDG_RISE = (0.95, 0.82, 0.88)
COLOR_WHITE = (1.0, 1.0, 1.0)

# Fertility → color mapping
FERTILITY_COLORS = {
    "low": COLOR_LOW_FERTILITY,
    "high": COLOR_HIGH_FERTILITY,
    "peak": COLOR_PEAK_FERTILITY,
    "ovulation": COLOR_OVULATION,
    "pregnancy": COLOR_PREGNANCY,
    "pdg_rise": COLOR_PDG_RISE,
}

# Hormone line colors (R, G, B) — from Chart-Icons SVG
HORMONE_COLORS = {
    "e3g": (0x10/255, 0x9E/255, 0x6F/255),  # #109E6F green
    "pdg": (0x19/255, 0x89/255, 0xBC/255),  # #1989BC blue-teal
    "lh":  (0x88/255, 0x28/255, 0xE2/255),  # #8828E2 purple
    "fsh": (0xED/255, 0x95/255, 0x12/255),  # #ED9512 orange
}

# --- Table ---
TABLE_HEADER_H = 30.0
TABLE_ROW_H = 21.0

# Fertility cell background in table
TABLE_PEAK_BG = (1.0, 0.89, 0.89)
TABLE_HIGH_BG = (0.88, 0.97, 0.88)
TABLE_LOW_BG = COLOR_WHITE

# --- Symptom grid ---
SYMPTOM_CELL_W = 17.0
SYMPTOM_ROW_H = 12.0
SYMPTOM_LABEL_W = 52.0
SYMPTOM_CAT_GAP_PORTRAIT = 4.0
SYMPTOM_CAT_GAP_LANDSCAPE = 16.0
XAXIS_BAR_H = 31.0

 # --- Typography ---
# FONT_REGULAR = "Helvetica"
# FONT_BOLD = "Helvetica-Bold"
FONT_REGULAR = "ResistSansText-Light"
FONT_BOLD    = "ResistSansText-Regular"

FONT_SIZE_SECTION_TITLE = 14
FONT_SIZE_SUBTITLE = 9
FONT_SIZE_BODY = 8
FONT_SIZE_SMALL = 6
FONT_SIZE_LABEL = 7
FONT_SIZE_STAT_VALUE = 18
FONT_SIZE_PAGE_NUM = 8

# --- Text colors ---
COLOR_TEXT_DARK = (0.1, 0.1, 0.1)
COLOR_TEXT_GRAY = (0.45, 0.45, 0.45)
COLOR_TEXT_LIGHT = (0.65, 0.65, 0.65)
COLOR_BORDER = (0.85, 0.85, 0.85)
COLOR_INITO_PINK = (0.91, 0.30, 0.45)

# --- Orientation constants ---
PORTRAIT = "portrait"
LANDSCAPE = "landscape"

# --- Disclaimer text ---
DISCLAIMER_TITLE = "DISCLAIMER: THIS REPORT DOES NOT PROVIDE MEDICAL ADVICE."
DISCLAIMER_BODY = (
    "This information, including but not limited to text, graphics, images, and other material "
    "contained in this report, is for informational purposes only. It is based on test results "
    "and symptoms provided by the user. Nothing in this report is intended to be a substitute "
    "for professional medical advice, diagnosis, or treatment."
)

# --- Static FAQ content ---
FAQ_CONTENT = [
    {
        "question": "How do my hormones behave during a typical cycle?",
        "type": "timeline",
        "answer_intro": (
            "Your cycle is driven by four key hormones that rise and fall in a predictable pattern:"
        ),
        "timeline": [
            ("Follicular phase (CD1–CD13):", "FSH rises to stimulate follicle growth; E3G (estrogen) climbs steadily."),
            ("LH surge (CD13–CD15):", "A sharp LH spike triggers ovulation. This is your Peak Fertility window."),
            ("Ovulation (CD14–CD16):", "The dominant follicle releases an egg. E3G peaks just before."),
            ("Luteal phase (CD15–CD28):", "PdG (progesterone) rises sharply after ovulation, confirming the corpus luteum is active. FSH and LH drop back to baseline."),
            ("If no pregnancy:", "PdG falls, triggering menstruation and the start of a new cycle."),
        ],
    },
    {
        "question": "What are the ideal reference ranges for these hormones?",
        "type": "table",
        "columns": ["Hormone", "Follicular", "Ovulatory", "Luteal"],
        "rows": [
            ("E3G", "< 40 µg/g Cr", "40–100 µg/g Cr", "< 20 µg/g Cr"),
            ("LH", "2–15 mIU/mL", "15–80 mIU/mL", "< 15 mIU/mL"),
            ("PdG", "< 5 µg/mg Cr", "< 5 µg/mg Cr", "≥ 7.9 µg/mg Cr"),
            ("FSH", "3–10 mIU/mL", "4–25 mIU/mL", "1–9 mIU/mL"),
        ],
        "note": (
            "Reference ranges are population averages. Individual values vary. "
            "Always discuss your specific results with a healthcare provider."
        ),
    },
    {
        "question": "How does Inito identify \"Peak Fertility\"?",
        "type": "text",
        "answer": (
            "Inito identifies Peak Fertility on the cycle day when your LH reading is the highest "
            "(the LH surge peak) AND your E3G is elevated. This combination pinpoints the 24–48 hour "
            "window of highest conception probability. The day before and the day of Peak Fertility "
            "are your best days to try to conceive."
        ),
    },
    {
        "question": "How does Inito \"Confirm\" Ovulation?",
        "type": "text",
        "answer": (
            "Ovulation is confirmed when your PdG level rises to ≥ 7.9 µg/mg Cr in the days "
            "after your LH surge (typically CD16–CD22). This sustained PdG rise shows that the corpus "
            "luteum formed successfully and progesterone is being produced — a reliable sign that "
            "ovulation occurred. Inito labels this day as 'Ovulation Confirmed (PdG Rise)'."
        ),
    },
    {
        "question": "What does Basal Body Temperature (BBT) tell me?",
        "type": "text",
        "answer": (
            "BBT is your resting body temperature measured first thing in the morning before any "
            "activity. After ovulation, progesterone causes a small but sustained rise of ~0.2–0.5 °F "
            "(0.1–0.3 °C). Tracking BBT alongside hormone readings helps confirm the pattern and can "
            "indicate if the luteal phase is long enough to support implantation. BBT alone cannot "
            "predict ovulation — it only confirms it after the fact."
        ),
    },
]

# --- Static Article content ---
ARTICLES = [
    {
        "title": "What Your Hormone Chart Reveals About Your Cycle",
        "thumbnail": "article_1.jpeg",
        "url": "https://blog.inito.com/what-your-hormone-chart-reveals-about-your-cycle/",
    },
    {
        "title": "Master hormones with Inito, your step-by-step guide",
        "thumbnail": "article_2.jpeg",
        "url": "https://blog.inito.com/master-hormones-with-inito/",
    },
    {
        "title": "LH Rise vs. LH Surge vs. Peak Fertility: What's the Difference?",
        "thumbnail": "article_3.jpeg",
        "url": "https://blog.inito.com/lh-rise-vs-lh-surge-vs-peak-fertility/",
    },
    {
        "title": "How a Fertility Monitor Can Aid Your TTC Journey",
        "thumbnail": "article_4.jpeg",
        "url": "https://blog.inito.com/how-a-fertility-monitor-can-aid-your-ttc-journey/",
    },
    {
        "title": "Real Stories of PCOS Insights From 250+ Inito Users",
        "thumbnail": "article_5.jpeg",
        "url": "https://blog.inito.com/real-stories-of-pcos-insights-from-inito-users/",
    },
    {
        "title": "A Complete Guide to Testing with the Inito Fertility Monitor",
        "thumbnail": "article_6.jpeg",
        "url": "https://blog.inito.com/a-complete-guide-to-testing-with-the-inito-fertility-monitor/",
    },
]

INITO_WEBSITE_URL = "https://www.inito.com"
INITO_EMAIL = "help@inito.com"
INITO_SUPPORT_URL = "https://support.inito.com"
INITO_SOCIAL = {
    "facebook": "https://www.facebook.com/share/g/18sMwDk6JR/",
    "instagram": "https://www.instagram.com/initofertility/",
    "youtube": "https://www.youtube.com/@Inito",
    "tiktok": "https://www.tiktok.com/@initofertility",
    "tiktok1": "https://www.tiktok.com/in/about",
}
