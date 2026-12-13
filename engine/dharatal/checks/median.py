"""Median openings on a divided highway (IRC:SP:84-2019 clause 2.14).

Each opening lets traffic cross or turn across the median, so openings too close
together multiply conflict points. In open country they shall not be closer than
2 km; in a built-up area not closer than 500 m. An opening is 18 to 20 m long
(longer only where there is no storage lane).
"""

from __future__ import annotations

import re

from ..chainage import parse_number
from ..models import Requirement
from .base import ReviewContext, ev, fmt, km

OPEN_COUNTRY_M = 2000.0
BUILT_UP_M = 500.0
_BUILT = re.compile(r"built[\s-]*up|urban|town|village\s+section|habitation", re.I)


def _requirement() -> Requirement:
    return Requirement(
        ref="IRC:SP:84-2019, clause 2.14.1 (median openings)",
        text="In open country, median openings shall not be spaced closer than 2 km. In built up area ... the spacing "
             "between two median openings shall not be less than 500 m.",
        basis="code", status="cross_checked",
    )


def median_spacing(ctx: ReviewContext) -> None:
    run = ctx.start("MO-01", "Median openings are spaced as the manual requires", "code")
    if int(ctx.particulars.get("lanes") or 4) < 4:
        run.skipped_reason = "Not a divided highway."
        return
    by_doc: dict[str, list] = {}
    for rec in ctx.of_kind("median"):
        at = ctx.pos(rec, "design")
        if at is not None:
            by_doc.setdefault(rec.doc_id, []).append((at, rec))
    for rows in by_doc.values():
        rows.sort(key=lambda r: r[0])
        for (a, ra), (b, rb) in zip(rows, rows[1:]):
            run.examined += 1
            built = bool(_BUILT.search(str(ra.get("setting") or ""))) and bool(_BUILT.search(str(rb.get("setting") or "")))
            need = BUILT_UP_M if built else OPEN_COUNTRY_M
            gap = b - a
            if gap + 0.5 >= need or gap < 1.0:
                continue
            where = "built-up area" if built else "open country"
            ctx.flag(
                run,
                key=["median", round(a), round(b)],
                severity="major",
                title=f"Median openings at {km(a)} and {km(b)} are {fmt(round(gap))} m apart; {where} needs {fmt(need)} m",
                detail=(f"The list of median openings has one at {km(a)} and the next at {km(b)}, {fmt(round(gap))} m apart. "
                        f"In {where} IRC:SP:84 allows openings no closer than {fmt(need)} m, to limit the points where "
                        "traffic turns across the median."),
                evidence=[ev("Median opening", ra), ev("Next median opening", rb)],
                requirement=_requirement(),
                action="Close or move one of the openings, or record the stretch as built-up in Schedule B with the reasons.",
                subject=f"Median openings {km(a)} to {km(b)}",
                chainage=b,
            )


ALL = [median_spacing]
