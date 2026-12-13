"""Vertical clearance of a bridge above the highest flood level, by design discharge.

IRC:5-2015 clause 106.8.2 sets the minimum clearance between the HFL and the
lowest point of the deck of a high-level bridge with a flat soffit, by the
design discharge of the stream. Too little clearance lets floating debris
strike the deck and the bridge back up the flood.
"""

from __future__ import annotations

from ..extract.lexicon import lexicon
from ..models import Requirement
from .base import ReviewContext, ev, fmt, km

# IRC:5-2015, clause 106.8.2: (discharge up to, in cumecs; minimum clearance, in mm).
CLEARANCE_BY_DISCHARGE = [
    (0.3, 150),
    (3.0, 450),
    (30.0, 600),
    (300.0, 900),
    (3000.0, 1200),
    (float("inf"), 1500),
]
NOT_HIGH_LEVEL = {"causeway", "syphon"}   # submersible and controlled-flow crossings follow other rules


def min_clearance_mm(discharge: float) -> int:
    for upto, mm in CLEARANCE_BY_DISCHARGE:
        if discharge <= upto:
            return mm
    return CLEARANCE_BY_DISCHARGE[-1][1]


def _band(discharge: float) -> str:
    lower = 0.0
    for upto, _ in CLEARANCE_BY_DISCHARGE:
        if discharge <= upto:
            if upto == float("inf"):
                return f"above {fmt(lower)} cumecs"
            return f"above {fmt(lower)} and up to {fmt(upto)} cumecs" if lower else f"up to {fmt(upto)} cumecs"
        lower = upto
    return ""


REQUIREMENT = Requirement(
    ref="IRC:5-2015, clause 106.8.2 (vertical clearance over HFL)",
    text=("Minimum clearance from the HFL to the lowest point of the deck: 150 mm up to 0.3 cumecs; 450 mm up to 3; "
          "600 mm up to 30; 900 mm up to 300; 1,200 mm up to 3,000; 1,500 mm above 3,000 cumecs."),
    basis="code",
    status="cross_checked",
)


def clearance_above_hfl(ctx: ReviewContext) -> None:
    run = ctx.start("HY-01", "Bridge soffit clears the HFL by the minimum for its design discharge", "code")
    lex = lexicon()
    pool = ctx.of_kind("hydrology") + [r for r in ctx.of_kind("structure") if r.get("hfl") is not None]
    for rec in pool:
        if rec.scope == "existing" or rec.get("type") in NOT_HIGH_LEVEL:
            continue
        q, hfl, soffit = rec.get("discharge"), rec.get("hfl"), rec.get("soffit_level")
        if q is None or hfl is None or soffit is None or q <= 0:
            continue
        run.examined += 1
        clearance = round((soffit - hfl) * 1000.0)
        needed = min_clearance_mm(q)
        if clearance >= needed:
            continue
        chainage = rec.get("chainage")
        what = lex.label(rec.get("type")).lower() if rec.get("type") else "bridge"
        where = f" at {km(chainage)}" if chainage is not None else ""
        position = "above" if clearance >= 0 else "below"
        ctx.flag(
            run,
            key=["hfl", rec.get("type"), round(chainage or 0, -1)],
            severity="major",
            title=(f"Soffit of the {what}{where} is {fmt(abs(clearance))} mm {position} the HFL; IRC:5 requires "
                   f"{fmt(needed)} mm for a design discharge of {fmt(q)} cumecs"),
            detail=(f"Soffit level {fmt(soffit, 3)} m less HFL {fmt(hfl, 3)} m is {fmt(clearance)} mm. For a design "
                    f"discharge {_band(q)} the clearance must be at least {fmt(needed)} mm, so the deck is "
                    f"{fmt(needed - clearance)} mm too low and floating debris can strike it in a flood."),
            evidence=[ev("Design discharge", rec, "discharge", f"{fmt(q)} cumecs"),
                      ev("HFL", rec, "hfl", f"{fmt(hfl, 3)} m"),
                      ev("Soffit level", rec, "soffit_level", f"{fmt(soffit, 3)} m")],
            requirement=REQUIREMENT,
            action=("Raise the deck, or confirm the design discharge and HFL from the hydraulic calculation, and revise "
                    "the profile and the GAD."),
            subject="Clearance above HFL",
            chainage=chainage,
            confidence=0.9,
        )


ALL = [clearance_above_hfl]
