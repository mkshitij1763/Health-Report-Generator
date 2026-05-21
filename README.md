# Health Report Generator

A Python service that turns raw hormone and symptom data from the **Inito Fertility Monitor** into a pixel-perfect, multi-section PDF health report. The report gives users a longitudinal view of their cycle history, hormone trends, symptom patterns, and educational content — all in a single shareable document.

---

## Features

- **Auto orientation** — portrait (≤ 33 CDs) or landscape (> 33 CDs) based on cycle data
- **Gap compression** — long no-test / no-symptom stretches collapse into inline `· Nd gap ·` pills
- **Pregnancy cycle support** — bars and charts clip at confirmation day; pink pregnancy badge appended
- **Long-cycle chunking** — cycles > 48 effective CDs are split into paginated chart rows
- **Two-pass rendering** — accurate `current / total` page numbers and working TOC hyperlinks
- **Six report sections** plus cover and table of contents

| Section | Content |
|---|---|
| 0a — Cover | Patient name, report date, Inito branding |
| 0b — Table of Contents | Clickable links to each section |
| 1 — Cycle Overview | Avg cycle/period length · colour-coded day bars · gap badges |
| 2 — Cycles Comparison | Stacked hormone charts (E3G · PdG · LH · FSH) per cycle |
| 3 — Daily Hormone Values | Per-cycle chart + day-by-day hormone table |
| 4 — Daily Symptom Logs | Per-cycle chart + dot-grid for flow, pain, mood, sex, discharge, symptoms |
| 5 — FAQ | Static reference content + hormone range table |
| 6 — Useful Articles | Article card grid + Inito footer with social links |

---

## Tech Stack

| Concern | Library |
|---|---|
| PDF generation | ReportLab 4 (canvas API) |
| Hormone charts | matplotlib |
| Image handling | Pillow |
| Input validation | Pydantic v2 |

---

## Requirements

- Python 3.11+
- Dependencies listed in `requirements.txt`

```
reportlab==4.2.5
matplotlib==3.9.2
pillow==10.4.0
pydantic==2.8.2
```

Install with:

```bash
pip install -r requirements.txt
```

---

## Usage

```bash
python -m health_report.generate_report <input.json> <output.pdf>
```

Example:

```bash
python -m health_report.generate_report sample_input.json report.pdf
```

---

## Input Format

The input is a JSON file with user metadata and an array of cycles. Every cycle must have at least one hormone reading.

```json
{
  "user": {
    "name": "Jane Doe",
    "generated_date": "2026-05-21"
  },
  "cycles": [
    {
      "cycle_id": "c1",
      "start_date": "2026-01-01",
      "end_date": "2026-01-28",
      "cycle_length": 28,
      "is_pregnancy": false,
      "pregnancy_confirmed_cd": null,
      "hormone_readings": [
        {
          "cycle_day": 1,
          "date": "2026-01-01",
          "time": "08:30",
          "fertility": "low",
          "e3g": 12.5,
          "pdg": 0.3,
          "lh": 4.2,
          "fsh": 8.1,
          "bbt": 97.6
        }
      ],
      "symptom_logs": [
        {
          "cycle_day": 1,
          "date": "2026-01-01",
          "flow": "medium",
          "pelvic_pain": "light",
          "sex": null,
          "sex_drive": "medium",
          "mood": ["calm", "happy"],
          "vaginal_discharge": null,
          "symptoms": ["cramps"],
          "pregnancy_test": null
        }
      ]
    }
  ]
}
```

### Field reference

**Hormone reading**

| Field | Type | Values |
|---|---|---|
| `cycle_day` | int | 1-based cycle day |
| `date` | string | `YYYY-MM-DD` |
| `time` | string? | `HH:MM` (optional) |
| `fertility` | string? | `low` · `high` · `peak` · `ovulation` · `pdg_rise` |
| `e3g` | float? | mg/ml |
| `pdg` | float? | µg/ml |
| `lh` | float? | mIU/mL |
| `fsh` | float? | mIU/mL |
| `bbt` | float? | °F |

**Symptom log**

| Field | Type | Values |
|---|---|---|
| `flow` | string? | `none` · `spotting` · `light` · `medium` · `heavy` |
| `pelvic_pain` | string? | `none` · `light` · `moderate` · `severe` |
| `sex` | string? | `unprotected` · `protected` |
| `sex_drive` | string? | `low` · `medium` · `high` |
| `mood` | string[]? | `calm` · `happy` · `anxious` · `irritated` · `sad` · `energetic` · … |
| `vaginal_discharge` | string? | `creamy` · `sticky` · `eggwhite` · `watery` · `clumpy` · `foul_odor` |
| `symptoms` | string[]? | `cramps` · `headache` · `acne` · `backache` · `fatigue` · `cravings` · … |
| `pregnancy_test` | string? | `negative` · `positive` |

Null fields mean no data logged — they render as `–` in tables and are hidden in symptom grids.

---

## Project Structure

```
health_report/
├── generate_report.py          # CLI entry point
├── models.py                   # Pydantic input models
├── orientation.py              # Global orientation + gap/chunk computation
├── pdf_builder.py              # Two-pass PDF orchestrator
├── page_shell.py               # Header + footer on every page
├── chart.py                    # matplotlib hormone chart → PNG bytes
├── constants.py                # Colors, fonts, spacing
├── sections/
│   ├── cover.py
│   ├── toc.py
│   ├── cycle_overview.py
│   ├── cycle_comparison.py
│   ├── hormone_values.py
│   ├── symptom_logs.py
│   ├── faq.py
│   └── articles.py
└── assets/
    ├── fonts/                  # Resist Sans Text OTF/TTF
    ├── article_thumbnails/     # 6 article images
    ├── social_icons/           # Facebook, Instagram, YouTube, TikTok
    └── *.png / *.jpg           # Logo and cover background images
```

---

## Key Design Decisions

**Gap compression** — any run of ≥ 28 consecutive cycle days with no hormone tests (Sections 2 & 3) or no hormone tests *and* no symptom logs (Section 4) is collapsed into an inline pill. This prevents a single untested stretch from inflating the effective cycle length and forcing unnecessary landscape / chunked rendering.

**8-day High Fertility propagation** — from the first HF reading, up to 8 consecutive days are filled as High Fertility (stopping early at Peak / Ovulation Confirmed). This matches the display logic in the Inito app and is applied to the colour-coded bars in Section 1 and the phase bands in all charts.

**Two-pass rendering** — page 1 is a dry run to count pages per section; page 2 writes the real PDF with correct `current / total` footers and TOC page numbers.

**Portrait vs landscape** — the orientation is computed once from the maximum *effective* cycle length across all selected cycles and all sections. All sections share the same orientation so the report is consistently one page size throughout.

---

## Sample Inputs

| File | Description |
|---|---|
| `sample_input.json` | 5 mixed cycles — portrait report |
| `sample_input2.json` | Cycles with pregnancy |
| `sample_input3.json` | Landscape cycles with gaps |
| `sample_input4.json` | 6 cycles including 200-day PCOS cycle with 150-day gap |
