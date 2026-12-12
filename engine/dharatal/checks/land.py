"""The proposed road, its right of way and the land to be acquired."""

from __future__ import annotations

import re
from collections import defaultdict
from math import isclose

from ..models import CheckRun, Record, Requirement
from .arithmetic import _by_table
from .base import ReviewContext, arithmetic, consistency, ev, fmt, km
from .code import declared_deviations

FOUR_LANE_ROW_M = 60
_ROW = re.compile(r"\b(?:p?row|right[\s-]+of[\s-]+way)\b", re.I)


def _interval(ctx: ReviewContext, row: Record) -> tuple[float, float] | None:
    a, b = ctx.pos(row, "design", "ch_from"), ctx.pos(row, "design", "ch_to")
    return (a, b) if a is not None and b is not None and b > a else None


def _proposed(row: Record) -> float | None:
    width = row.get("proposed_row_m")
    if width is None and row.get("existing_row_m") is not None and row.get("additional_width_m") is not None:
        width = row.get("existing_row_m") + row.get("additional_width_m")
    return width


def _additional(row: Record) -> float | None:
    width = row.get("additional_width_m")
    if width is None and row.get("existing_row_m") is not None and row.get("proposed_row_m") is not None:
        width = max(0, row.get("proposed_row_m") - row.get("existing_row_m"))
    return width


def _type(row: Record) -> str:
    return re.sub(r"[\s-]+", "", str(row.get("tcs_type", ""))).upper()


def formation_fit(ctx: ReviewContext, run: CheckRun, rows: list[Record]) -> None:
    # The type schedule and its dimensions may be printed separately. Only
    # use a type-wide definition if all its stated widths agree.
    definitions = defaultdict(dict)
    for r in ctx.of_kind("tcs_width"):
        if _type(r) and r.get("formation_width_m") is not None:
            definitions[_type(r)][r.get("formation_width_m")] = r
    sections = []
    for tcs in ctx.of_kind("segment"):
        if tcs.group != "tcs" or tcs.scope == "existing" or not (bounds := _interval(ctx, tcs)):
            continue
        source = tcs
        if tcs.get("formation_width_m") is None:
            widths = definitions[_type(tcs)]
            if len(widths) != 1:
                continue
            source = next(iter(widths.values()))
        sections.append((*bounds, tcs, source))

    for row in rows:
        width = _proposed(row)
        if width is None or not (bounds := _interval(ctx, row)):
            continue
        for start, end, tcs, source in sections:
            a, b = max(start, bounds[0]), min(end, bounds[1])
            if b <= a:
                continue
            run.examined += 1
            formation = source.get("formation_width_m")
            if width >= formation:
                continue
            evidence = [ev("Right of way", row), ev("Typical cross-section", tcs)]
            if source is not tcs:
                evidence.append(ev("Formation width for this type", source))
            ctx.flag(
                run, key=[a, b, width, formation, _type(tcs)], severity="major",
                title=f"Proposed ROW of {fmt(width)} m cannot fit the {fmt(formation)} m formation at {km(a)}",
                detail=f"From {km(a)} to {km(b)} the cross-section needs {fmt(formation - width)} m more land width.",
                evidence=evidence, chainage=a, subject=f"{km(a)} to {km(b)}",
                requirement=consistency("The proposed right of way must contain the full formation."),
                action="Reconcile the land plan and the typical cross-section for this stretch.",
            )


def coverage(ctx: ReviewContext, run: CheckRun, rows: list[Record]) -> None:
    start, end = ctx.limits()
    tol = ctx.tolerances["length_m"]

    def report(word: str, a: float, b: float, *sources: Record) -> None:
        if b - a <= tol:
            return
        ctx.flag(
            run, key=[word, a, b], severity="major" if b - a >= 100 else "minor",
            title=f"{fmt(b - a)} m {word} in ROW coverage from {km(a)} to {km(b)}",
            detail=f"The right-of-way schedule {'omits' if word == 'gap' else 'lists twice'} this stretch.",
            evidence=[ev("ROW stretch", r) for r in sources], chainage=a, subject=f"{km(a)} to {km(b)}",
            requirement=Requirement(ref="Completeness of the right-of-way schedule",
                                    text="Each stretch of the project must be covered once.", basis="completeness"),
            action="Check the adjoining chainages and supply a continuous right-of-way schedule.",
        )

    # A separate acquisition statement may list only places where land is
    # needed. It cannot fill a gap in the ROW schedule or create an overlap.
    for table in _by_table(rows).values():
        spans = [
            (*bounds, r) for r in table
            if (r.get("existing_row_m") is not None or r.get("proposed_row_m") is not None)
            and (bounds := _interval(ctx, r))
        ]
        spans.sort(key=lambda s: (s[0], -s[1]))
        frontier, previous = start, None
        for a, b, row in spans:
            run.examined += 1
            if start is not None:
                a = max(a, start)
            if end is not None:
                b = min(b, end)
            if b <= a:
                continue
            if frontier is not None and a > frontier:
                neighbours = [previous, row] if previous else [row]
                report("gap", frontier, a, *neighbours)
            elif previous and a < frontier:
                report("overlap", a, min(frontier, b), previous, row)
            if frontier is None or b > frontier:
                frontier, previous = b, row
        if spans and end is not None and frontier is not None:
            report("gap", frontier, end, previous or spans[0][2])


def land_area(ctx: ReviewContext, run: CheckRun, rows: list[Record]) -> None:
    # An area-only statement can use a corresponding width schedule when
    # both boundaries match and there is a single unambiguous width.
    widths = defaultdict(dict)
    for r in rows:
        width = _additional(r)
        if width is not None and (bounds := _interval(ctx, r)):
            widths[bounds][width] = r

    for key, table in _by_table(ctx.of_kind("row", totals=True)).items():
        details = []
        for r in table:
            stated = r.get("land_area_ha")
            if r.is_total:
                if stated is None or not details or any(x.get("land_area_ha") is None for x in details):
                    continue
                if re.search(r"\bsub[\s-]*total\b", r.src().snippet or "", re.I):
                    continue
                expected = sum(x.get("land_area_ha") for x in details)
                evidence = [ev("Stated total", r)] + [ev("Land area", x, "land_area_ha") for x in details]
                subject, at = "Total land area", None
                calculation = f"The {len(details)} listed areas sum to {fmt(expected, 4)} ha."
                details = []  # a later total (the next village) sums only the rows after this one
            else:
                details.append(r)
                if stated is None or not (bounds := _interval(ctx, r)):
                    continue
                width = _additional(r)
                evidence = [ev("Land statement", r)]
                if width is None:
                    if len(widths[bounds]) != 1:
                        continue
                    width, source = next(iter(widths[bounds].items()))
                    evidence.append(ev("Right of way", source))
                # Area uses the length printed in the statement's own frame.
                length = r.get("ch_to") - r.get("ch_from")
                expected = length * width / 10000
                at = bounds[0]
                subject = f"Land area from {km(at)} to {km(bounds[1])}"
                calculation = f"{fmt(length)} m × {fmt(width)} m of additional width gives {fmt(expected, 4)} ha."
            run.examined += 1
            difference, tolerance = abs(stated - expected), 0.1 * expected
            if difference <= tolerance or isclose(difference, tolerance):
                continue
            ctx.flag(
                run, key=[*key, at, stated, round(expected, 6)], severity="major",
                title=f"{subject} is {fmt(stated, 4)} ha against {fmt(expected, 4)} ha calculated",
                detail=f"{calculation} The difference exceeds 10% of the calculated area.",
                evidence=evidence, chainage=at, subject=subject,
                requirement=arithmetic("Acquired area in hectares equals length times additional width in metres "
                                       "divided by 10,000. The total must agree with the sum of the areas."),
                action="Check the land widths, chainages and hectare conversion, then reconcile the total.",
            )


def minimum_row(ctx: ReviewContext, run: CheckRun, rows: list[Record]) -> None:
    if ctx.particulars.get("lanes") != 4:
        run.skipped_reason = "The four-lane ROW guidance does not apply or the lane count is unknown."
        return
    exceptions = [(a, b) for a, b, r in declared_deviations(ctx)
                  if _ROW.search(f"{r.src().caption} {r.src().snippet}")]
    for r in ctx.of_kind("deviation"):
        if r.doc_kind not in ("schedule_b", "schedule_d"):
            continue
        if not (_ROW.search(f"{r.src().caption} {r.src().snippet}") or r.get("proposed_row_m") is not None):
            continue
        if bounds := _interval(ctx, r):
            exceptions.append(bounds)
        elif r.get("modified_provision") and r.get("ch_from") is None and r.get("ch_to") is None:
            run.skipped_reason = "The schedule declares a project-wide right-of-way deviation."
            return
    for r in rows:
        width = _proposed(r)
        if width is None or not (bounds := _interval(ctx, r)):
            continue
        a, b = bounds
        run.examined += 1
        if width >= FOUR_LANE_ROW_M or any(lo <= a and hi >= b for lo, hi in exceptions):
            continue
        ctx.flag(
            run, key=[a, b, width], severity="advisory",
            title=f"Four-lane ROW of {fmt(width)} m is below {FOUR_LANE_ROW_M} m at {km(a)}",
            detail=f"From {km(a)} to {km(b)} the proposed right of way is {fmt(width)} m. "
                   "No ROW deviation covering this stretch was found in the schedules.",
            evidence=[ev("Proposed right of way", r)], chainage=a, subject=f"{km(a)} to {km(b)}",
            requirement=Requirement(ref="IRC:SP:84-2019, clause 2.3 (Right-of-Way)", basis="code",
                                    text="A minimum right of way of 60 m should be available for a four-lane highway.",
                                    status="cross_checked"),
            action="Confirm the available land or cite the approved deviation for this stretch.",
        )


def land_checks(ctx: ReviewContext) -> None:
    rows = ctx.of_kind("row")
    for check_id, title, check, missing in (
        ("LA-01", "Formation fits the proposed right of way", formation_fit, "No overlapping ROW and stated formation widths."),
        ("LA-02", "ROW covers the project exactly once", coverage, "No ROW widths with usable chainages."),
        ("LA-03", "Land areas agree with widths and totals", land_area, "No comparable land areas or totals."),
        ("LA-04", "Four-lane right of way", minimum_row, "No proposed ROW widths with usable chainages."),
    ):
        run = ctx.start(check_id, title, "completeness" if check_id == "LA-02" else "cross_document")
        if not rows:
            run.skipped_reason = "No ROW or land statement table with stretches."
            continue
        check(ctx, run, rows)
        if not run.examined and not run.skipped_reason:
            run.skipped_reason = missing


ALL = [land_checks]
