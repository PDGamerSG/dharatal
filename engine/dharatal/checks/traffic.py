"""Design traffic: the msa a DPR states, recomputed from its own traffic inputs.

IRC:37-2018 (clause 4.6) gives the cumulative number of standard axles over the
design period as

    N = 365 x [(1 + r)^n - 1] / r x A x D x F

where A is the commercial vehicles per day in the year the road opens (in the
design direction on a divided road), r the annual growth rate, n the design
period in years, D the lane distribution factor and F the vehicle damage
factor. The pavement thickness follows from N, so a design traffic that is
lower than its own inputs give means an under-designed pavement.
"""

from __future__ import annotations

from ..models import Requirement
from .base import ReviewContext, ev, fmt
from .crossdoc import _majority_param

# IRC:37-2018, clause 4.5: share of the commercial vehicles on the design lane.
LDF_BY_LANES = {2: 0.50, 4: 0.75, 6: 0.60, 8: 0.45}
NH_DESIGN_PERIOD = 20          # years, IRC:37-2018 clause 4.2 for National Highways
UNDER = 0.90                   # stated below 90% of the computed traffic: under-designed
OVER = 1.25                    # stated above 125%: thicker, costlier pavement than needed


def _lanes(ctx: ReviewContext) -> int | None:
    lanes = ctx.particulars.get("lanes")
    if lanes:
        return int(lanes)
    stated = _majority_param(ctx, "lanes")
    return int(stated[0]) if stated else None


def cumulative_msa(cvpd: float, growth_pct: float, years: int, ldf: float, vdf: float, divided: bool) -> float:
    r = growth_pct / 100.0
    growth = ((1 + r) ** years - 1) / r if r else float(years)
    a = cvpd / 2.0 if divided else cvpd
    return 365.0 * growth * a * ldf * vdf / 1e6


def _requirement(text: str) -> Requirement:
    return Requirement(ref="IRC:37-2018, clauses 4.2 to 4.6 (design traffic)", text=text, basis="code", status="cross_checked")


def design_traffic(ctx: ReviewContext) -> None:
    run = ctx.start("TR-01", "Design traffic agrees with the DPR's own traffic inputs", "code")
    lanes = _lanes(ctx)
    found = {name: _majority_param(ctx, name) for name in
             ("design_traffic_msa", "commercial_traffic_cvpd", "traffic_growth_pct", "vehicle_damage_factor")}
    if any(v is None for v in found.values()):
        return  # nothing to examine: the DPR does not state every input
    run.examined += 1
    msa, cvpd, growth, vdf = (found[k][0] for k in
                              ("design_traffic_msa", "commercial_traffic_cvpd", "traffic_growth_pct", "vehicle_damage_factor"))
    divided = (lanes or 4) >= 4
    ldf = LDF_BY_LANES.get(lanes or 4, 0.75)
    computed = cumulative_msa(cvpd, growth, NH_DESIGN_PERIOD, ldf, vdf, divided)
    if UNDER * computed <= msa <= OVER * computed:
        return
    under = msa < computed
    evidence = [ev("Design traffic stated", found["design_traffic_msa"][1], "value", f"{fmt(msa)} msa"),
                ev("Commercial vehicles per day at opening", found["commercial_traffic_cvpd"][1], "value", fmt(cvpd)),
                ev("Traffic growth rate", found["traffic_growth_pct"][1], "value", f"{fmt(growth)}%"),
                ev("Vehicle damage factor", found["vehicle_damage_factor"][1], "value", f"{vdf:g}")]
    split = "half of them in the design direction, " if divided else ""
    working = (f"N = 365 x [(1 + {fmt(growth / 100, 3)})^{NH_DESIGN_PERIOD} - 1] / {fmt(growth / 100, 3)} x "
               f"{fmt(cvpd)} CVPD ({split}lane distribution factor {ldf:g}) x VDF {vdf:g} = {fmt(computed, 1)} msa.")
    ctx.flag(
        run,
        key=["msa", round(msa, 1), round(computed)],
        severity="major" if under else "minor",
        title=(f"Design traffic of {fmt(msa)} msa is {'below' if under else 'above'} the {fmt(computed, 1)} msa "
               "that the DPR's own traffic inputs give"),
        detail=(working + (" The pavement is designed for less traffic than the DPR forecasts, so it is likely to be too thin."
                           if under else " The pavement is designed for more traffic than the DPR forecasts, which adds cost.")),
        evidence=evidence,
        requirement=_requirement("N = 365 x [(1 + r)^n - 1] / r x A x D x F, with a design period of 20 years for a National Highway."),
        action=("Recompute the design traffic from the traffic survey, then redesign the pavement crust for it. "
                "Correct the BOQ quantities that follow from the layer thicknesses."),
        subject="Design traffic",
        confidence=0.9,
    )


def lane_distribution(ctx: ReviewContext) -> None:
    run = ctx.start("TR-02", "Lane distribution factor suits the carriageway", "code")
    lanes = _lanes(ctx)
    stated = _majority_param(ctx, "lane_distribution_factor")
    if stated is None:
        return
    if lanes not in LDF_BY_LANES:
        run.skipped_reason = "Lane configuration not known."
        return
    run.examined += 1
    expected = LDF_BY_LANES[lanes]
    if abs(stated[0] - expected) < 0.005:
        return
    road = "single two-lane carriageway" if lanes == 2 else f"divided {lanes}-lane road ({lanes // 2} lanes each way)"
    ctx.flag(
        run,
        key=["ldf", lanes, round(stated[0], 2)],
        severity="major" if stated[0] < expected else "minor",
        title=f"Lane distribution factor {stated[0]:g} is used; IRC:37 sets {expected:g} for a {road}",
        detail=(f"The design lane of a {road} carries {fmt(expected * 100, 0)}% of the commercial vehicles "
                + ("in its direction. " if lanes > 2 else "of both directions. ")
                + ("A smaller factor understates the design traffic." if stated[0] < expected else "A larger factor overstates it.")),
        evidence=[ev("Lane distribution factor stated", stated[1], "value", f"{stated[0]:g}")],
        requirement=_requirement("Lane distribution factor: 0.50 for a single two-lane carriageway; 0.75, 0.60 and 0.45 for "
                                 "divided roads with two, three and four lanes in each direction."),
        action="Use the lane distribution factor of IRC:37 for this carriageway and recompute the design traffic.",
        subject="Lane distribution factor",
    )


ALL = [design_traffic, lane_distribution]
