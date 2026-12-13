"""Design traffic: the msa a DPR states, recomputed from its own traffic inputs.

IRC:37-2018 (clause 4.6) gives the cumulative number of standard axles over the
design period as

    N = 365 x [(1 + r)^n - 1] / r x A x D x F

where A is the commercial vehicles per day in the year the road opens (in the
design direction on a divided road), r the annual growth rate, n the design
period in years, D the lane distribution factor and F the vehicle damage
factor. The pavement thickness follows from N, so a design traffic that is
lower than its own inputs give means an under-designed pavement.

The classified traffic count is converted to passenger car units with the
equivalency factors of IRC:64-1990 (Table 1), and the traffic projected for the
design year is compared with the design service volume of the proposed lanes
(IRC:SP:73-2018 for two lanes, IRC:SP:84-2019 for four).
"""

from __future__ import annotations

from ..models import Requirement
from .base import ReviewContext, arithmetic, ev, fmt, km, plural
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
    if not 0.5 <= vdf <= 15.0:
        # A whole-fleet VDF lies in this range; a smaller value is the factor of one light class read in its place.
        run.examined -= 1
        run.skipped_reason = f"The vehicle damage factor read ({vdf:g}) is not a whole-fleet value."
        return
    divided = (lanes or 4) >= 4
    ldf = LDF_BY_LANES.get(lanes or 4, 0.75)
    # IRC:37 clause 4.2.2: no less than 5% a year (TR-05 reports a lower rate).
    rate = max(growth, 5.0)
    computed = cumulative_msa(cvpd, rate, NH_DESIGN_PERIOD, ldf, vdf, divided)
    if UNDER * computed <= msa <= OVER * computed:
        return
    under = msa < computed
    evidence = [ev("Design traffic stated", found["design_traffic_msa"][1], "value", f"{fmt(msa)} msa"),
                ev("Commercial vehicles per day at opening", found["commercial_traffic_cvpd"][1], "value", fmt(cvpd)),
                ev("Traffic growth rate", found["traffic_growth_pct"][1], "value", f"{fmt(growth)}%"),
                ev("Vehicle damage factor", found["vehicle_damage_factor"][1], "value", f"{vdf:g}")]
    split = "half of them in the design direction, " if divided else ""
    working = (f"N = 365 × [(1 + {fmt(rate / 100, 3)})^{NH_DESIGN_PERIOD} − 1] / {fmt(rate / 100, 3)} × "
               f"{fmt(cvpd)} CVPD ({split}lane distribution factor {ldf:g}) × VDF {vdf:g} = {fmt(computed, 1)} msa.")
    ctx.flag(
        run,
        key=["msa", round(msa, 1), round(computed)],
        severity="major" if under else "minor",
        title=(f"Design traffic of {fmt(msa)} msa is {'below' if under else 'above'} the {fmt(computed, 1)} msa "
               "that the DPR's own traffic inputs give"),
        detail=(working + (" The pavement is designed for less traffic than the DPR forecasts, so it is likely to be too thin."
                           if under else " The pavement is designed for more traffic than the DPR forecasts, which adds cost.")),
        evidence=evidence,
        requirement=_requirement("N = 365 × [(1 + r)^n − 1] / r × A × D × F, with a design period of 20 years for a National Highway."),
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


# IRC:64-1990, Table 1: PCU factor of each vehicle class as (lowest, highest). A class the table
# gives two values for, or that a count may name loosely, carries both ends.
PCU_FACTORS = {
    "two_wheeler": (0.5, 0.5),        # motor cycle or scooter
    "car": (1.0, 1.0),                # passenger car, pick-up van
    "three_wheeler": (1.0, 1.0),      # auto-rickshaw
    "lcv": (1.5, 1.5),                # light commercial vehicle
    "tractor": (1.5, 1.5),            # agricultural tractor
    "mini_bus": (1.5, 3.0),           # not named in Table 1: between an LCV and a bus
    "bus": (3.0, 3.0),
    "truck": (3.0, 3.0),
    "mav": (4.5, 4.5),                # truck-trailer, multi-axle and articulated trucks
    "tractor_trailer": (4.5, 4.5),
    "cycle": (0.5, 0.5),
    "cycle_rickshaw": (2.0, 2.0),
    "hand_cart": (3.0, 3.0),
    "horse_drawn": (4.0, 4.0),
    "bullock_cart": (6.0, 8.0),       # 8, or 6 for a smaller bullock cart
    "animal_drawn": (4.0, 8.0),       # horse-drawn to bullock cart
}
CLASS_NAMES = {
    "two_wheeler": "two-wheelers", "car": "cars", "three_wheeler": "three-wheelers", "lcv": "LCVs",
    "tractor": "tractors", "mini_bus": "mini buses", "bus": "buses", "truck": "trucks", "mav": "multi-axle trucks",
    "tractor_trailer": "tractor-trailers", "cycle": "cycles", "cycle_rickshaw": "cycle rickshaws",
    "hand_cart": "hand carts", "horse_drawn": "horse-drawn vehicles", "bullock_cart": "bullock carts",
    "animal_drawn": "animal-drawn vehicles", "other": "other vehicles",
}
PCU_TOLERANCE = 0.01                    # stated total within 1% of the computed PCU


def _classes(rec) -> list[tuple[str, float]]:
    return [(key.split(":")[1], value) for key, value in rec.attrs.items() if key.startswith("veh:")]


def _where(ctx: ReviewContext, rec) -> str:
    station = rec.get("station")
    at = rec.get("chainage")
    if station and at is not None:
        return f"{station} (Ch. {km(at)})"
    if station or at is not None:
        return str(station) if station else f"km {km(at)}"
    return f"row {rec.row} of the count"


def pcu_totals(ctx: ReviewContext) -> None:
    run = ctx.start("TR-03", "Totals of the traffic count agree with its vehicle classes and PCU factors", "arithmetic")
    rows = [r for r in ctx.of_kind("traffic_count") if _classes(r)]
    if not rows:
        run.skipped_reason = "No classified traffic count with vehicle classes as columns."
        return
    unread: set[str] = set()
    for rec in rows:
        if rec.get("_unread"):
            unread.update(rec.get("_unread"))
            continue  # a column the reader cannot place: its vehicles cannot be added up
        classes = _classes(rec)
        where = _where(ctx, rec)
        counted = sum(n for _, n in classes)
        stated = rec.get("total_vehicles")
        if stated is not None:
            run.examined += 1
            gap = stated - counted
            if abs(gap) > max(1.0, 0.001 * counted):
                ctx.flag(
                    run, key=["vehicles", rec.doc_id, rec.table, rec.row, stated, counted],
                    severity="major" if abs(gap) > 0.01 * counted else "minor",
                    title=f"Traffic count at {where} totals {fmt(stated)} vehicles per day; its classes add up to {fmt(counted)}",
                    detail=(f"The {plural(len(classes), 'vehicle-class column')} of this row add up to "
                            f"{fmt(counted)} vehicles per day, {fmt(abs(gap))} {'fewer' if gap > 0 else 'more'} than the stated total."),
                    evidence=[ev("Total vehicles stated", rec, "total_vehicles"), ev("Count by vehicle class", rec)],
                    requirement=arithmetic("The total of a classified count equals the sum of its vehicle classes."),
                    action="Correct the count or its total, then carry the corrected traffic into the projections.",
                    subject=f"Traffic count at {where}", chainage=rec.get("chainage"),
                )
        stated = rec.get("total_pcu")
        if stated is None or any(cls not in PCU_FACTORS for cls, _ in classes):
            continue
        run.examined += 1
        low = sum(n * PCU_FACTORS[cls][0] for cls, n in classes)
        high = sum(n * PCU_FACTORS[cls][1] for cls, n in classes)
        if low * (1 - PCU_TOLERANCE) <= stated <= high * (1 + PCU_TOLERANCE):
            continue
        expected = low if stated < low else high
        off = (stated - expected) / expected * 100 if expected else 0.0
        end = 0 if stated < low else 1
        working = " + ".join(f"{fmt(n)} {CLASS_NAMES[cls]} x {PCU_FACTORS[cls][end]:g}" for cls, n in classes if n)
        ctx.flag(
            run, key=["pcu", rec.doc_id, rec.table, rec.row, stated, round(expected)],
            severity="major",
            title=(f"Traffic count at {where} totals {fmt(stated)} PCU per day; its vehicle counts give "
                   f"{fmt(expected)} PCU ({fmt(abs(off), 1)}% {'more' if off > 0 else 'less'})"),
            detail=(f"With the PCU factors of IRC:64: {working} = {fmt(expected)} PCU per day. "
                    + ("The stated total overstates the traffic, which can justify more lanes than the road needs."
                       if off > 0 else "The stated total understates the traffic, so the capacity and the pavement may be too small.")),
            evidence=[ev("Total PCU stated", rec, "total_pcu"), ev("Count by vehicle class", rec)],
            requirement=Requirement(
                ref="IRC:64-1990, clause 7.1 and Table 1 (PCU equivalency factors)", basis="code", status="cross_checked",
                text=("Motor cycle or scooter 0.5; car, pick-up van or auto-rickshaw 1.0; agricultural tractor or LCV 1.5; "
                      "truck or bus 3.0; truck-trailer or tractor-trailer 4.5; cycle 0.5; cycle-rickshaw 2.0; hand cart 3.0; "
                      "horse-drawn vehicle 4.0; bullock cart 8.0 (6 for a smaller cart)."),
            ),
            action="Recompute the PCU of the count with the IRC:64 factors and carry the corrected traffic into the projections and the lane requirement.",
            subject=f"Traffic count at {where}", chainage=rec.get("chainage"),
        )
    if not run.examined and unread:
        run.skipped_reason = "The count has columns that are not a known vehicle class: " + ", ".join(sorted(unread)) + "."


# Design service volume in PCU per day.
TWO_LANE_DSV = {"plain": 10_000, "rolling": 8_500, "hilly": 6_000}       # IRC:SP:73-2018 clause 2.17, Table 2.8
FOUR_LANE_DSV = {"plain_rolling": (40_000, 60_000), "hilly": (20_000, 30_000)}  # IRC:SP:84-2019 Table 2.9, LOS B and C
TERRAIN_WORDS = {"plain": "plain", "rolling": "rolling", "plain_rolling": "plain and rolling", "hilly": "mountainous and steep"}


def _terrain(ctx: ReviewContext) -> str:
    text = str(ctx.particulars.get("terrain") or "plain_rolling").lower()
    if any(w in text for w in ("mountain", "steep", "hill")):
        return "hilly"
    return text if text in ("plain", "rolling") else "plain_rolling"


def _two_lane(terrain: str) -> tuple[int, int]:
    """(lowest, highest) two-lane service volume for the terrain; plain and rolling together carry both."""
    if terrain == "plain_rolling":
        return TWO_LANE_DSV["rolling"], TWO_LANE_DSV["plain"]
    return TWO_LANE_DSV[terrain], TWO_LANE_DSV[terrain]


TWO_LANE_REQ = Requirement(
    ref="IRC:SP:73-2018, clause 2.17 and Table 2.8 (MoRTH circular RW/NH-33044/37/2015/S&R(R) of 26.05.2016)",
    text="Design service volume of a two-lane highway: 10,000 PCU per day in plain terrain, 8,500 in rolling and 6,000 in mountainous and steep terrain.",
    basis="code", status="cross_checked")
FOUR_LANE_REQ = Requirement(
    ref="IRC:SP:84-2019, clauses 2.18 and 2.19 and Table 2.9",
    text=("Design service volume of a four-lane highway: 40,000 PCU per day at level of service B and 60,000 at level of "
          "service C in plain and rolling terrain; 20,000 and 30,000 in mountainous and steep terrain. The highway is to be "
          "widened to six lanes when its traffic reaches the level of service C volume."),
    basis="code", status="cross_checked")


def lane_capacity(ctx: ReviewContext) -> None:
    run = ctx.start("TR-04", "Proposed lanes suit the traffic projected for the design year", "code")
    stated = [r for r in ctx.of_kind("param") if r.get("name") == "traffic_design_pcu"]
    if not stated:
        run.skipped_reason = "No design-year traffic in PCU per day is stated."
        return
    lanes = _lanes(ctx)
    if lanes not in (2, 4):
        run.skipped_reason = ("Lane configuration not known." if lanes is None
                              else f"No design service volume for a {lanes}-lane road in IRC:SP:73 or IRC:SP:84.")
        return
    rec = max(stated, key=lambda r: r.get("value"))
    design = rec.get("value")
    base = _majority_param(ctx, "traffic_base_pcu")
    terrain = _terrain(ctx)
    words = TERRAIN_WORDS[terrain]
    run.examined += 1
    evidence = [ev("Design-year traffic", rec, "value", f"{fmt(design)} PCU per day")]
    growth = ""
    if base is not None and base[0]:
        evidence.append(ev("Base-year traffic", base[1], "value", f"{fmt(base[0])} PCU per day"))
        growth = f" The design-year traffic is {fmt(design / base[0], 2)} times the base-year traffic of {fmt(base[0])} PCU per day."
    assumed = (" Terrain was not stated by the officer and is taken as plain and rolling."
               if ctx.particulars.get("terrain_assumed") else "")
    low2, high2 = _two_lane(terrain)
    if lanes == 2 and design > high2:
        ctx.flag(
            run, key=["capacity", 2, terrain, round(design)], severity="major",
            title=(f"Design-year traffic of {fmt(design)} PCU per day exceeds the {fmt(high2)} PCU per day "
                   f"a two-lane road carries in {words} terrain"),
            detail=(f"The proposed two-lane road will be over its design service volume before the design year.{growth}"
                    f" Four lanes are warranted.{assumed}"),
            evidence=evidence, requirement=TWO_LANE_REQ, subject="Lanes against design-year traffic",
            action="Review the lane configuration against the traffic projection, or justify two lanes with a staged-widening plan.",
            confidence=0.75 if assumed else 0.9,
        )
    elif lanes == 4:
        los_b, los_c = FOUR_LANE_DSV["plain_rolling" if terrain != "hilly" else "hilly"]
        if design > los_c:
            ctx.flag(
                run, key=["capacity", 4, terrain, round(design)], severity="major",
                title=(f"Design-year traffic of {fmt(design)} PCU per day is above the {fmt(los_c)} PCU per day "
                       "at which a four-lane road is to be widened to six lanes"),
                detail=(f"In {words} terrain a four-lane highway carries {fmt(los_b)} PCU per day at level of service B and "
                        f"{fmt(los_c)} at level of service C, the warrant for six lanes.{growth} The proposed four lanes "
                        f"reach that warrant before the design year.{assumed}"),
                evidence=evidence, requirement=FOUR_LANE_REQ, subject="Lanes against design-year traffic",
                action=("Check the traffic projection. If it holds, propose six lanes, or four lanes with land, structures "
                        "and a median wide enough to add the third lane on each side."),
                confidence=0.75 if assumed else 0.9,
            )
        elif design < low2:
            ctx.flag(
                run, key=["overdesign", 4, terrain, round(design)], severity="advisory",
                title=(f"Design-year traffic of {fmt(design)} PCU per day is within the {fmt(low2)} PCU per day "
                       "a two-lane road with paved shoulders can carry"),
                detail=(f"Four lanes are proposed, but a two-lane road with paved shoulders serves this traffic in {words} terrain "
                        f"until the design year.{growth} Four-laning may be justified on other grounds, which the DPR should state.{assumed}"),
                evidence=evidence, requirement=TWO_LANE_REQ, subject="Lanes against design-year traffic",
                action="State why four lanes are proposed (safety, network role, freight corridor), or consider two lanes with paved shoulders.",
                confidence=0.75 if assumed else 0.9,
            )


MIN_GROWTH_PCT = 5.0      # IRC:37-2018 clause 4.2.2
MIN_CBR_PCT = 5.0         # IRC:37-2018 clause 6.4.3, for more than 450 CVPD
CBR_TRAFFIC_CVPD = 450.0


def growth_floor(ctx: ReviewContext) -> None:
    run = ctx.start("TR-05", "Commercial traffic growth is taken at no less than 5% a year", "code")
    growth = _majority_param(ctx, "traffic_growth_pct")
    if growth is None:
        return
    run.examined += 1
    if growth[0] + 1e-9 >= MIN_GROWTH_PCT:
        return
    ctx.flag(
        run,
        key=["growth", round(growth[0], 2)],
        severity="major",
        title=f"Commercial traffic growth of {growth[0]:g}% a year is used; IRC:37 sets a minimum of 5%",
        detail=(f"The design traffic is computed with a growth rate of {growth[0]:g}% a year. Where the estimated rate is "
                "below 5%, or there is no data to estimate it, IRC:37 requires 5% for commercial vehicles. A lower rate "
                "understates the design traffic and the pavement thickness."),
        evidence=[ev("Growth rate stated", growth[1], "value", f"{growth[0]:g}%")],
        requirement=Requirement(ref="IRC:37-2018, clause 4.2.2 (traffic growth rate)", basis="code", status="cross_checked",
                                text="When the estimated growth rate is less than 5 per cent, a minimum annual growth rate "
                                     "of 5 per cent should be used for commercial vehicles for estimating the design traffic."),
        action="Recompute the design traffic with a growth rate of at least 5% a year and redesign the pavement for it.",
        subject="Traffic growth rate",
    )


def subgrade_cbr(ctx: ReviewContext) -> None:
    run = ctx.start("TR-06", "Subgrade CBR is above 5% for a road with more than 450 CVPD", "code")
    cbr, cvpd = _majority_param(ctx, "design_cbr_pct"), _majority_param(ctx, "commercial_traffic_cvpd")
    if cbr is None or cvpd is None:
        return
    run.examined += 1
    if cvpd[0] <= CBR_TRAFFIC_CVPD or cbr[0] > MIN_CBR_PCT:
        return
    ctx.flag(
        run,
        key=["cbr", round(cbr[0], 1)],
        severity="major",
        title=f"Subgrade CBR of {cbr[0]:g}% is designed for; IRC:37 needs more than 5% for {fmt(cvpd[0])} CVPD",
        detail=(f"The road carries {fmt(cvpd[0])} commercial vehicles per day, more than 450, and the pavement is designed "
                f"on a subgrade CBR of {cbr[0]:g}%. IRC:37 requires an effective subgrade CBR above 5% for such roads: the "
                "subgrade must be improved (a selected-soil or stabilised layer) before the crust is designed."),
        evidence=[ev("Design CBR", cbr[1], "value", f"{cbr[0]:g}%"), ev("Commercial vehicles per day", cvpd[1], "value", fmt(cvpd[0]))],
        requirement=Requirement(ref="IRC:37-2018, clause 6.4.3 (effective subgrade CBR)", basis="code", status="cross_checked",
                                text="The effective subgrade CBR should be more than 5% for roads estimated to carry more "
                                     "than 450 commercial vehicles per day (two-way) in the year of construction."),
        action="Provide an improved subgrade to raise the effective CBR above 5%, and redesign the pavement on it.",
        subject="Subgrade CBR",
    )


def count_duration(ctx: ReviewContext) -> None:
    run = ctx.start("TR-07", "Traffic counts cover at least seven days", "code")
    for rec in ctx.of_kind("param"):
        if rec.get("name") != "count_days":
            continue
        run.examined += 1
        days = int(rec.get("value"))
        if days >= 7:
            continue
        duration = plural(days, "day")
        ctx.flag(
            run, key=["count_days", days], severity="major",
            title=f"Traffic count covers only {duration} of the seven days required",
            detail=(f"The reported count spans {duration}. A shorter count can miss differences between "
                    "weekday and weekend traffic and distort the daily average used for pavement design."),
            evidence=[ev("Traffic count duration", rec, "value", duration)],
            requirement=Requirement(
                ref="IRC:37-2018, clause 4.1.3 (traffic volume count)", basis="code", status="cross_checked",
                text="Estimation of the present day average traffic should be based on the seven-day "
                     "24-hour traffic volume count made in accordance with IRC:9[15].",
            ),
            action="Provide a seven-day, 24-hour traffic count under IRC:9 and recompute the average daily traffic.",
            subject="Traffic count duration",
        )
    if not run.examined:
        run.skipped_reason = "No traffic count duration is stated."


ALL = [design_traffic, lane_distribution, pcu_totals, lane_capacity, growth_floor, subgrade_cbr, count_duration]
