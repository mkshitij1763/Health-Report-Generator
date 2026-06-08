#!/usr/bin/env python3
"""
CLI entry point for Health Report PDF generation.

Usage:
    python -m health_report.generate_report <input.json> <output.pdf>

    or:
    python generate_report.py input.json output.pdf
"""

import json
import sys
import os


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}

    if len(args) < 2:
        print("Usage: python -m health_report.generate_report <input.json> <output.pdf> [--low-as-gap]")
        sys.exit(1)

    input_path = args[0]
    output_path = args[1]
    treat_low_as_gap = "--low-as-gap" in flags

    if not os.path.exists(input_path):
        print(f"Error: Input file not found: {input_path}")
        sys.exit(1)

    # Import here to avoid slow startup when checking args
    from .models import ReportInput
    from .pdf_builder import build_pdf

    print(f"Loading data from {input_path}...")
    with open(input_path, "r") as f:
        raw = json.load(f)

    try:
        report = ReportInput(**raw)
    except Exception as e:
        print(f"Error: Invalid input data — {e}")
        sys.exit(1)

    print(f"Generating PDF for {len(report.cycles)} cycle(s)...")

    try:
        pdf_bytes = build_pdf(report, treat_low_as_gap=treat_low_as_gap)
    except Exception as e:
        print(f"Error: Report generation failed — {e}")
        raise

    with open(output_path, "wb") as f:
        f.write(pdf_bytes)

    size_kb = len(pdf_bytes) // 1024
    print(f"Report saved to {output_path} ({size_kb} KB)")


if __name__ == "__main__":
    main()
