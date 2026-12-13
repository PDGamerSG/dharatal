"""Access to the project highway (IRC:SP:84-2019 clause 2.12.1).

Access is partially controlled. National Highways, State Highways and Major
District Roads may join where they cross; a village road or Other District Road
may join only at least 3 km from the nearest intersection, so that the highway
is not turned into a string of side roads.
"""

from __future__ import annotations

import re

from ..models import Requirement
from .base import ReviewContext, ev, fmt, km

MINOR_ACCESS_M = 3000.0
_MINOR = re.compile(r"village|\bODR\b|other\s+district|\bVR\b|minor\s+junction|cart\s+track", re.I)


def _text(rec) -> str:
    return " ".join(str(rec.get(a) or "") for a in ("junction_type", "cross_road", "type", "description"))


def minor_access(ctx: ReviewContext) -> None:
    run = ctx.start("JN-01", "Village roads join at least 3 km from the nearest intersection", "code")
    if int(ctx.particulars.get("lanes") or 4) < 4:
        run.skipped_reason = "Access control applies to four-lane highways."
        return
    by_doc: dict[str, list] = {}
    for rec in ctx.of_kind("junction"):
        at = ctx.pos(rec, "design")
        if at is not None:
            by_doc.setdefault(rec.doc_id, []).append((at, rec))
    seen: set[int] = set()
    for rows in by_doc.values():
        rows.sort(key=lambda r: r[0])
        for i, (at, rec) in enumerate(rows):
            if not _MINOR.search(_text(rec)):
                continue
            run.examined += 1
            others = [(abs(o - at), o, r) for j, (o, r) in enumerate(rows) if j != i and abs(o - at) > 1.0]
            if not others:
                continue
            gap, near_at, near = min(others, key=lambda x: x[0])
            if gap >= MINOR_ACCESS_M or round(at, -1) in seen:
                continue
            if _MINOR.search(_text(near)) and at < near_at:
                continue  # two village roads too close: reported once, at the later one
            seen.add(round(at, -1))
            ctx.flag(
                run,
                key=["minor-access", round(at, -1)],
                severity="minor",
                title=f"Village road junction at {km(at)} is {fmt(round(gap))} m from the junction at {km(near_at)}; the manual needs 3 km",
                detail=(f"The junction list joins a village road or other district road at {km(at)}. The nearest intersection "
                        f"is at {km(near_at)}, {fmt(round(gap))} m away. Access to the project highway is partially controlled: "
                        "such roads may join only 3 km or more from the nearest intersection; nearer ones should be taken to "
                        "the service road."),
                evidence=[ev("Village road junction", rec), ev("Nearest intersection", near)],
                requirement=Requirement(
                    ref="IRC:SP:84-2019, clause 2.12.1 (iv) (access control)",
                    text="Intersection with Village Roads and Other District Roads, subject to a minimum distance of 3 km "
                         "from the nearest intersection.",
                    basis="code", status="cross_checked",
                ),
                action="Connect the village road to a service road or to the nearest permitted intersection, and revise Schedule B.",
                subject=f"Junction at {km(at)}",
                chainage=at,
            )


ALL = [minor_access]
