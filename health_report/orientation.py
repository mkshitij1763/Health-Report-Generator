"""
Computes global PDF orientation from all selected cycles.

Rules (from PRD HR-LAY-1 through HR-LAY-5):
  - overall_max_effective_length < 32  → PORTRAIT, x-axis = 32 CDs
  - overall_max_effective_length 32-46 → LANDSCAPE, x-axis = 46 CDs
  - any cycle effective_length >= 46   → LANDSCAPE + chunking at 46 CDs

Gap definitions per section:
  Section 1: gap = consecutive CDs with NO fertility rating
  Sections 2, 3: gap = consecutive CDs with NO hormone tests
  Section 4: gap = consecutive CDs with NO hormone tests AND NO symptom logs
"""

from __future__ import annotations
from dataclasses import dataclass
from .models import Cycle
from .constants import PORTRAIT, LANDSCAPE, PORTRAIT_MAX_CDS, LANDSCAPE_MAX_CDS


GAP_THRESHOLD = 28  # minimum consecutive CDs to qualify as a collapsible gap


def _find_gaps(flags: list[bool]) -> list[int]:
    """Return list of consecutive-False run lengths."""
    gaps = []
    run = 0
    for active in flags:
        if active:
            if run:
                gaps.append(run)
                run = 0
        else:
            run += 1
    if run:
        gaps.append(run)
    return gaps


def effective_length_s1(cycle: Cycle) -> int:
    """Section 1: subtract gaps where no fertility rating for >= 28 CDs."""
    flags = []
    reading_map = {r.cycle_day: r for r in cycle.hormone_readings}
    for cd in range(1, cycle.cycle_length + 1):
        r = reading_map.get(cd)
        flags.append(bool(r and r.has_fertility_rating()))
    gaps = _find_gaps(flags)
    collapsed = sum(g for g in gaps if g >= GAP_THRESHOLD)
    return max(1, cycle.cycle_length - collapsed)


def effective_length_s23(cycle: Cycle) -> int:
    """Sections 2 & 3: subtract gaps where no hormone tests for >= 28 CDs."""
    flags = []
    reading_map = {r.cycle_day: r for r in cycle.hormone_readings}
    for cd in range(1, cycle.cycle_length + 1):
        r = reading_map.get(cd)
        flags.append(bool(r and r.has_hormone_data()))
    gaps = _find_gaps(flags)
    collapsed = sum(g for g in gaps if g >= GAP_THRESHOLD)
    return max(1, cycle.cycle_length - collapsed)


def effective_length_s4(cycle: Cycle) -> int:
    """Section 4: subtract gaps where no tests AND no symptom logs for >= 28 CDs."""
    reading_map = {r.cycle_day: r for r in cycle.hormone_readings}
    symptom_map = {s.cycle_day: s for s in cycle.symptom_logs}
    flags = []
    for cd in range(1, cycle.cycle_length + 1):
        r = reading_map.get(cd)
        s = symptom_map.get(cd)
        has_hormone = bool(r and r.has_hormone_data())
        has_symptom = s is not None
        flags.append(has_hormone or has_symptom)
    gaps = _find_gaps(flags)
    collapsed = sum(g for g in gaps if g >= GAP_THRESHOLD)
    return max(1, cycle.cycle_length - collapsed)


@dataclass
class OrientationResult:
    mode: str              # PORTRAIT or LANDSCAPE
    axis_cds: int          # 32 or 46
    overall_max: int       # the computed max effective length
    needs_chunking: bool   # any cycle has effective >= 46 CDs


def compute_orientation(cycles: list[Cycle], include_s4: bool = True) -> OrientationResult:
    """
    Compute the global orientation for the report.
    include_s4: pass False if Section 4 is hidden (all-sex-only cycles).
    """
    overall_max = 0
    for cycle in cycles:
        s1 = effective_length_s1(cycle)
        s23 = effective_length_s23(cycle)
        effective_lengths = [s1, s23]
        if include_s4:
            s4 = effective_length_s4(cycle)
            effective_lengths.append(s4)
        local_max = max(effective_lengths)
        overall_max = max(overall_max, local_max)

    if overall_max < PORTRAIT_MAX_CDS:
        return OrientationResult(
            mode=PORTRAIT,
            axis_cds=PORTRAIT_MAX_CDS,
            overall_max=overall_max,
            needs_chunking=False,
        )
    else:
        return OrientationResult(
            mode=LANDSCAPE,
            axis_cds=LANDSCAPE_MAX_CDS,
            overall_max=overall_max,
            needs_chunking=overall_max >= LANDSCAPE_MAX_CDS,
        )


def get_hormone_gaps(cycle: Cycle) -> list[tuple[int, int]]:
    """
    Return list of (start_cd, length) for hormone-test gaps >= GAP_THRESHOLD.
    start_cd is the first CD of the gap.
    Period days always break a gap even when no hormone test was taken.
    """
    reading_map = {r.cycle_day: r for r in cycle.hormone_readings}
    period_cds = ({s.cycle_day for s in cycle.symptom_logs
                   if s.flow and s.flow not in (None, "none")} |
                  {r.cycle_day for r in cycle.hormone_readings if r.fertility == "period"})
    result = []
    run_start = None
    run_len = 0
    for cd in range(1, cycle.cycle_length + 1):
        r = reading_map.get(cd)
        has_data = bool(r and r.has_hormone_data()) or cd in period_cds
        if has_data:
            if run_len >= GAP_THRESHOLD:
                result.append((run_start, run_len))
            run_start = None
            run_len = 0
        else:
            if run_start is None:
                run_start = cd
            run_len += 1
    if run_len >= GAP_THRESHOLD and run_start is not None:
        result.append((run_start, run_len))
    return result


def get_fertility_gaps(cycle: Cycle) -> list[tuple[int, int]]:
    """Return list of (start_cd, length) for fertility-rating gaps >= GAP_THRESHOLD.
    Period days always break a gap even when no fertility rating was logged.
    """
    reading_map = {r.cycle_day: r for r in cycle.hormone_readings}
    period_cds = ({s.cycle_day for s in cycle.symptom_logs
                   if s.flow and s.flow not in (None, "none")} |
                  {r.cycle_day for r in cycle.hormone_readings if r.fertility == "period"})
    result = []
    run_start = None
    run_len = 0
    for cd in range(1, cycle.cycle_length + 1):
        r = reading_map.get(cd)
        has_rating = bool(r and r.has_fertility_rating()) or cd in period_cds
        if has_rating:
            if run_len >= GAP_THRESHOLD:
                result.append((run_start, run_len))
            run_start = None
            run_len = 0
        else:
            if run_start is None:
                run_start = cd
            run_len += 1
    if run_len >= GAP_THRESHOLD and run_start is not None:
        result.append((run_start, run_len))
    return result


def get_combined_gaps(cycle: Cycle) -> list[tuple[int, int]]:
    """Return gaps for Section 4: no hormone tests AND no symptom logs."""
    reading_map = {r.cycle_day: r for r in cycle.hormone_readings}
    symptom_map = {s.cycle_day: s for s in cycle.symptom_logs}
    result = []
    run_start = None
    run_len = 0
    for cd in range(1, cycle.cycle_length + 1):
        r = reading_map.get(cd)
        s = symptom_map.get(cd)
        has_data = bool(r and r.has_hormone_data()) or (s is not None)
        if has_data:
            if run_len >= GAP_THRESHOLD:
                result.append((run_start, run_len))
            run_start = None
            run_len = 0
        else:
            if run_start is None:
                run_start = cd
            run_len += 1
    if run_len >= GAP_THRESHOLD and run_start is not None:
        result.append((run_start, run_len))
    return result


def get_cycle_chunks(cycle: Cycle, axis_cds: int = LANDSCAPE_MAX_CDS) -> list[tuple[int, int]]:
    """
    Split a long cycle into axis_cds-wide chunks.
    Returns list of (start_cd, end_cd) inclusive pairs.
    """
    chunks = []
    cd = 1
    while cd <= cycle.cycle_length:
        end = min(cd + axis_cds - 1, cycle.cycle_length)
        chunks.append((cd, end))
        cd += axis_cds
    return chunks


def get_dynamic_chunks_s4(
    cycle: Cycle,
    cdw: float = 15.0,
    gap_pill_w: float = 50.0,
) -> list[tuple[int, int]]:
    """
    Like get_dynamic_chunks but uses combined (hormone + symptom) gaps for Section 4.
    Budget uses 15 pt per CD (matching _CELL_W in symptom_logs.py).
    """
    budget = LANDSCAPE_MAX_CDS * cdw  # 720 pt

    reading_map = {r.cycle_day: r for r in cycle.hormone_readings}
    symptom_map = {s.cycle_day: s for s in cycle.symptom_logs}

    gap_ranges: list[tuple[int, int]] = []
    run_start: int | None = None
    run_len = 0
    for cd in range(1, cycle.cycle_length + 1):
        r = reading_map.get(cd)
        s = symptom_map.get(cd)
        # Include CDs with fertility ratings as active (not just numeric hormone data)
        has_data = bool(r and (r.has_hormone_data() or r.has_fertility_rating())) or (s is not None)
        if has_data:
            if run_start is not None and run_len >= GAP_THRESHOLD:
                gap_ranges.append((run_start, cd - 1))
            run_start = None
            run_len = 0
        else:
            if run_start is None:
                run_start = cd
            run_len += 1
    if run_start is not None and run_len >= GAP_THRESHOLD:
        gap_ranges.append((run_start, cycle.cycle_length))

    gap_starts = {gs: ge for gs, ge in gap_ranges}
    gap_cds: set[int] = set()
    for gs, ge in gap_ranges:
        for cd in range(gs, ge + 1):
            gap_cds.add(cd)

    elements: list[tuple[int, int, float]] = []
    cd = 1
    while cd <= cycle.cycle_length:
        if cd in gap_starts:
            ge = gap_starts[cd]
            elements.append((cd, ge, gap_pill_w))
            cd = ge + 1
        elif cd in gap_cds:
            cd += 1
        else:
            elements.append((cd, cd, cdw))
            cd += 1

    if not elements:
        return [(1, cycle.cycle_length)]

    chunks: list[tuple[int, int]] = []
    row_start = 0
    used = 0.0
    for i, (es, ee, ew) in enumerate(elements):
        if used == 0.0:
            used = ew
        elif used + ew <= budget + 0.5:
            used += ew
        else:
            chunks.append((elements[row_start][0], elements[i - 1][1]))
            row_start = i
            used = ew
    chunks.append((elements[row_start][0], elements[-1][1]))
    return chunks


def get_dynamic_chunks(
    cycle: Cycle,
    cdw: float = 16.0,
    gap_pill_w: float = 50.0,
) -> list[tuple[int, int]]:
    """
    Split a cycle into chart-row chunks using a width budget of
    LANDSCAPE_MAX_CDS * cdw points (736pt by default).

    - With 0 qualifying gaps: exactly LANDSCAPE_MAX_CDS CDs fit per row.
    - With qualifying gaps (>= GAP_THRESHOLD CDs without hormone data):
      each gap is collapsed to gap_pill_w pts, freeing space so more total
      CDs can be covered in that row.

    Returns list of (start_cd, end_cd) inclusive pairs.
    """
    budget = LANDSCAPE_MAX_CDS * cdw  # 768 pt

    # ── Find qualifying hormone gaps ──────────────────────────────────────────
    rmap = {r.cycle_day: r for r in cycle.hormone_readings}
    gap_ranges: list[tuple[int, int]] = []
    run_start: int | None = None
    run_len = 0
    for cd in range(1, cycle.cycle_length + 1):
        r = rmap.get(cd)
        # A CD counts as "active" if it has numeric hormone values OR a
        # fertility rating tag — fertility-only CDs (e.g. CD1-5 with a "low"
        # tag but no e3g/pdg numeric reading) should appear as individual
        # bars in the chart rather than being swallowed into a gap pill.
        has_data = bool(r and (r.has_hormone_data() or r.has_fertility_rating()))
        if has_data:
            if run_start is not None and run_len >= GAP_THRESHOLD:
                gap_ranges.append((run_start, cd - 1))
            run_start = None
            run_len = 0
        else:
            if run_start is None:
                run_start = cd
            run_len += 1
    if run_start is not None and run_len >= GAP_THRESHOLD:
        gap_ranges.append((run_start, cycle.cycle_length))

    gap_starts = {gs: ge for gs, ge in gap_ranges}
    gap_cds: set[int] = set()
    for gs, ge in gap_ranges:
        for cd in range(gs, ge + 1):
            gap_cds.add(cd)

    # ── Build element sequence: (start_cd, end_cd, width) ────────────────────
    elements: list[tuple[int, int, float]] = []
    cd = 1
    while cd <= cycle.cycle_length:
        if cd in gap_starts:
            ge = gap_starts[cd]
            elements.append((cd, ge, gap_pill_w))
            cd = ge + 1
        elif cd in gap_cds:
            cd += 1  # interior of a gap — shouldn't reach here
        else:
            elements.append((cd, cd, cdw))
            cd += 1

    if not elements:
        return [(1, cycle.cycle_length)]

    # ── Greedy packing ────────────────────────────────────────────────────────
    chunks: list[tuple[int, int]] = []
    row_start = 0
    used = 0.0

    for i, (es, ee, ew) in enumerate(elements):
        if used == 0.0:
            # Always include at least one element per row
            used = ew
        elif used + ew <= budget + 0.5:
            used += ew
        else:
            chunks.append((elements[row_start][0], elements[i - 1][1]))
            row_start = i
            used = ew

    # Final row
    chunks.append((elements[row_start][0], elements[-1][1]))
    return chunks
