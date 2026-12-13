"""Economic viability: the EIRR a DPR states, recomputed from its own cost and benefit stream.

IRC:SP:30-2009 (clause 7.6) defines the internal rate of return as the
discount rate at which the discounted net benefits of the years add up to zero,
and clause 8.5 takes 12 percent a year as the minimum acceptable rate in India.
The NHAI terms of reference for a DPR (clause 6.1) ask for the EIRR of four
cases: base costs and benefits, costs plus 15%, benefits minus 15%, and both.
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..models import CheckRun, Record, Requirement
from .base import ReviewContext, ev, fmt, plural
from .crossdoc import _majority_param

HURDLE_PCT = 12.0          # IRC:SP:30-2009 clause 8.5
TOLERANCE_PP = 0.5         # stated and recomputed EIRR may differ by rounding of the stream
SENSITIVITY = 0.15         # NHAI terms of reference: costs +15%, benefits -15%
CASES = {
    "base": ("base costs and benefits", 1.0, 1.0),
    "cost": (f"costs plus {SENSITIVITY:.0%}", 1.0 + SENSITIVITY, 1.0),
    "benefit": (f"benefits minus {SENSITIVITY:.0%}", 1.0, 1.0 - SENSITIVITY),
    "both": (f"costs plus {SENSITIVITY:.0%} and benefits minus {SENSITIVITY:.0%}", 1.0 + SENSITIVITY, 1.0 - SENSITIVITY),
}

_UP = re.compile(r"\+|\bplus\b|increas|overrun|higher|escalat|more", re.I)
_DOWN = re.compile(r"(?<![a-z])-|\bminus\b|decreas|reduc|lower|less|shortfall|fall", re.I)


def npv(rate: float, flows: list[float]) -> float:
    """Net present value at the start of the first year of ``flows``."""
    return sum(f / (1.0 + rate) ** t for t, f in enumerate(flows))


def irr(flows: list[float]) -> float | None:
    """Internal rate of return in percent, by bisection; None if the flows never change sign.

    The rate is bracketed by scanning from -50% upwards in steps of half a
    percent, so that the first root of a stream that starts with costs is found.
    """
    if not any(f < 0 for f in flows) or not any(f > 0 for f in flows):
        return None
    lo = -0.5
    f_lo = npv(lo, flows)
    hi = None
    step = 0.005
    rate = lo
    while rate < 5.0:
        nxt = rate + step
        f_nxt = npv(nxt, flows)
        if f_lo == 0:
            return round(rate * 100.0, 6)
        if (f_lo < 0) != (f_nxt < 0):
            lo, hi = rate, nxt
            break
        rate, f_lo = nxt, f_nxt
    if hi is None:
        return None
    f_lo = npv(lo, flows)
    for _ in range(100):
        mid = (lo + hi) / 2.0
        f_mid = npv(mid, flows)
        if (f_lo < 0) == (f_mid < 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
        if hi - lo < 1e-10:
            break
    return (lo + hi) / 2.0 * 100.0


def case_eirr(costs: list[float], benefits: list[float], cost_factor: float = 1.0, benefit_factor: float = 1.0) -> float | None:
    return irr([benefit_factor * b - cost_factor * c for c, b in zip(costs, benefits)])


def classify_case(text: str) -> str | None:
    """'Base costs plus 15% and base benefits' -> 'cost'. None when the wording says neither."""
    parts = re.split(r"\band\b|&|,|;|/(?!\d)", text.lower())
    cost_up = any("cost" in p and _UP.search(p) for p in parts)
    benefit_down = any("benefit" in p and _DOWN.search(p) for p in parts)
    if cost_up and benefit_down:
        return "both"
    if cost_up:
        return "cost"
    if benefit_down:
        return "benefit"
    if re.search(r"\bbase\b", text, re.I):
        return "base"
    return None


def _requirement(text: str, ref: str = "IRC:SP:30-2009, clauses 7.6 and 8.5") -> Requirement:
    return Requirement(ref=ref, text=text, basis="code", status="cross_checked")


def _stream(ctx: ReviewContext) -> list[Record]:
    tables: dict[tuple[str, int | None], list[Record]] = defaultdict(list)
    for r in ctx.of_kind("economic"):
        tables[(r.doc_id, r.ltable if r.ltable is not None else r.table)].append(r)
    if not tables:
        return []
    return max(tables.values(), key=len)  # a report with one table per section: take the fullest


def economic_viability(ctx: ReviewContext) -> None:
    run = ctx.start("EC-01", "Economic viability: EIRR agrees with the cost and benefit stream and clears 12%", "code")
    rows = _stream(ctx)
    if len(rows) < 3:
        return  # the DPR gives no yearly stream to recompute from
    have_split = all(r.get("econ_cost") is not None and r.get("econ_benefit") is not None for r in rows)
    if have_split:
        costs = [abs(r.get("econ_cost")) for r in rows]
        benefits = [r.get("econ_benefit") for r in rows]
        computed = {k: case_eirr(costs, benefits, cf, bf) for k, (_, cf, bf) in CASES.items()}
    elif all(r.get("net_benefit") is not None for r in rows):
        computed = {"base": irr([r.get("net_benefit") for r in rows])}
    else:
        return
    base = computed["base"]
    if base is None:
        run.skipped_reason = "The net benefits of the stream never change sign, so it has no rate of return."
        return
    run.examined += 1
    first, last = rows[0], rows[-1]
    years = f"{len(rows)} years ({first.get('year') or 'first'} to {last.get('year') or 'last'})"
    stream_ev = ev(f"Cost and benefit stream, {years}", first)

    stated: dict[str, tuple[float, Record]] = {}
    unknown = 0
    for r in ctx.of_kind("eirr"):
        case = classify_case(str(r.get("sensitivity_case") or r.get("description") or ""))
        if case is None:
            unknown += 1
        elif case not in stated:
            stated[case] = (r.get("eirr"), r)
    if "base" not in stated:
        prose = _majority_param(ctx, "eirr_base_pct")
        if prose is not None:
            stated["base"] = prose

    recomputed = "; ".join(f"{CASES[k][0]} {fmt(v, 1)}%" for k, v in computed.items() if v is not None)
    base_ok = True
    if "base" in stated and abs(stated["base"][0] - base) > TOLERANCE_PP:
        base_ok = False
        said, rec = stated["base"]
        ctx.flag(
            run,
            key=["eirr-base", round(said, 1), round(base, 1)],
            severity="major",
            title=(f"Base-case EIRR of {fmt(said, 1)}% is stated; the DPR's own cost and benefit stream "
                   f"gives {fmt(base, 1)}%"),
            detail=(f"Discounting the net benefits of the {years} to zero gives an EIRR of {fmt(base, 1)}%, "
                    f"{fmt(abs(said - base), 1)} percentage points {'below' if base < said else 'above'} the "
                    f"{fmt(said, 1)}% the report states. Recomputed from the same stream: {recomputed}."),
            evidence=[ev("EIRR stated for the base case", rec, "eirr" if rec.kind == "eirr" else "value", f"{fmt(said, 1)}%"),
                      stream_ev],
            requirement=_requirement("The IRR is the discount rate at which the discounted benefits of the years equal "
                                     "the discounted costs (clause 7.6)."),
            action="Recompute the EIRR from the cost and benefit stream, or correct the stream, and restate the viability.",
            subject="EIRR",
            confidence=0.9,
        )
    elif "base" in stated:
        # The base case agrees: compare each stated sensitivity case with the same stream.
        for k in ("cost", "benefit", "both"):
            if k not in stated or computed.get(k) is None:
                continue
            said, rec = stated[k]
            if abs(said - computed[k]) <= TOLERANCE_PP:
                continue
            ctx.flag(
                run,
                key=["eirr-case", k, round(said, 1), round(computed[k], 1)],
                severity="minor",
                title=(f"EIRR of {fmt(said, 1)}% is stated for {CASES[k][0]}; the stream gives {fmt(computed[k], 1)}%"),
                detail=(f"Scaling the yearly costs by {CASES[k][1]:g} and the benefits by {CASES[k][2]:g} and discounting "
                        f"the net benefits to zero gives {fmt(computed[k], 1)}%."),
                evidence=[ev(f"EIRR stated for {CASES[k][0]}", rec, "eirr", f"{fmt(said, 1)}%"), stream_ev],
                requirement=_requirement("Sensitivity cases: base costs plus 15%, base benefits minus 15%, and both.",
                                         "NHAI terms of reference for DPR consultancy, clause 6.1 (Economic Analysis)"),
                action="Recompute the EIRR of the sensitivity case from the scaled stream.",
                subject="EIRR sensitivity",
                confidence=0.85,
            )

    if base < HURDLE_PCT:
        ctx.flag(
            run,
            key=["eirr-hurdle", round(base, 1)],
            severity="major",
            title=(f"Project is not economically viable at the 12% threshold: its cost and benefit stream "
                   f"gives an EIRR of {fmt(base, 1)}%"),
            detail=(f"The net benefits of the {years} give an EIRR of {fmt(base, 1)}%, below the 12% a year that "
                    f"IRC:SP:30 takes as the minimum acceptable rate. Recomputed: {recomputed}."
                    + ("" if base_ok else " The EIRR the report states is higher than the stream supports.")),
            evidence=[stream_ev] + ([ev("EIRR stated for the base case", stated["base"][1],
                                        "eirr" if stated["base"][1].kind == "eirr" else "value")] if "base" in stated else []),
            requirement=_requirement("For Indian conditions a discount rate, or minimum acceptable IRR, of 12 percent a "
                                     "year is generally acceptable (clause 8.5)."),
            action=("Review the costs and the road user benefits. If the stream is right, the project needs a "
                    "justification other than economic return, or a cheaper scheme."),
            subject="Economic viability",
            confidence=0.9,
        )

    if not have_split:
        return  # sensitivity cases need the costs and benefits separately
    missing = [k for k in ("cost", "benefit", "both") if k not in stated]
    if missing and unknown < len(missing):
        names = [CASES[k][0] for k in missing]
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        ctx.flag(
            run,
            key=["eirr-missing", *missing],
            severity="minor",
            title=f"EIRR is not reported for {plural(len(missing), 'sensitivity case')}: {listed}",
            detail=(f"The terms of reference ask for the EIRR with base costs and benefits, with costs plus 15%, with "
                    f"benefits minus 15%, and with both. Recomputed from the DPR's stream: {recomputed}."),
            evidence=[stream_ev] + ([ev("EIRR stated", stated["base"][1])] if "base" in stated else []),
            requirement=_requirement("Scenario I base costs and benefits; II costs plus 15%; III benefits minus 15%; "
                                     "IV costs plus 15% and benefits minus 15%.",
                                     "NHAI terms of reference for DPR consultancy, clause 6.1 (Economic Analysis)"),
            action="Report the EIRR and NPV for every sensitivity case.",
            subject="EIRR sensitivity",
        )


def _split_stream(ctx: ReviewContext, run: CheckRun) -> tuple[list[Record], list[Record]]:
    """Zero-benefit construction years and the operating years after the last of them."""
    rows = _stream(ctx)
    if not rows or any(r.get("econ_benefit") is None for r in rows):
        run.skipped_reason = "No economic stream with separate benefits for every year."
        return [], []
    construction = [i for i, r in enumerate(rows) if r.get("econ_benefit") == 0]
    if not construction:
        run.skipped_reason = "No zero-benefit year identifies construction in the economic stream."
        return [], []
    return [rows[i] for i in construction], rows[construction[-1] + 1:]


def analysis_period(ctx: ReviewContext) -> None:
    run = ctx.start("EC-02", "Economic analysis covers 15 to 20 years after construction", "code")
    construction, operating = _split_stream(ctx, run)
    if not construction:
        return
    run.examined += 1
    years = len(operating)
    if 15 <= years <= 20:
        return
    last = construction[-1]
    evidence = [ev("Last construction year with zero benefits", last)]
    if operating:
        evidence.append(ev("Final year of the analysis", operating[-1]))
    ctx.flag(
        run,
        key=["analysis-period", years],
        severity="advisory",
        title=f"Economic analysis covers {plural(years, 'operating year')} after construction",
        detail=(f"The last year with zero benefits is {last.get('year')}. The stream covers "
                f"{plural(years, 'year')} after completion, outside the 15 to 20 years generally "
                "considered for highway projects."),
        evidence=evidence,
        requirement=_requirement("A period of 15-20 years beyond the completion of the project is generally "
                                 "considered for highway projects", "IRC:SP:30-2009, clause 2.8 (analysis period)"),
        action="Justify the forecast period or revise the cost and benefit stream and recompute the EIRR.",
        subject="Economic analysis period",
    )


def economic_cost_factor(ctx: ReviewContext) -> None:
    run = ctx.start("EC-03", "Economic construction cost is 0.80 to 0.90 of the civil cost", "code")
    construction, _ = _split_stream(ctx, run)
    if not construction:
        return
    if any(r.get("econ_cost") is None for r in construction):
        run.skipped_reason = "Economic cost is missing for a construction year."
        return
    civil = _majority_param(ctx, "civil_cost_cr")
    if civil is None or civil[0] <= 0:
        run.skipped_reason = "No positive civil construction cost in Rs crore is stated."
        return

    run.examined += 1
    total = sum(abs(r.get("econ_cost")) for r in construction)
    factor = total / civil[0]
    if 0.80 - 1e-9 <= factor <= 0.90 + 1e-9:
        return
    comparison = "below 0.80" if factor < 0.80 else "above 0.90"
    evidence = [ev(f"Economic cost in {r.get('year')}", r, "econ_cost") for r in construction]
    evidence.append(ev("Civil construction cost", civil[1], "value", f"Rs {fmt(civil[0])} crore"))
    ctx.flag(
        run,
        key=["economic-cost-factor", round(total, 2), civil[0]],
        severity="advisory",
        title=f"Economic cost factor is {comparison} (rounded value {factor:.2f})",
        detail=(f"Economic costs in {plural(len(construction), 'construction year')} total Rs {fmt(total)} crore. "
                f"Dividing by the stated civil cost of Rs {fmt(civil[0])} crore gives a factor of {factor:.2f}. "
                "IRC:SP:30 cites 0.80 to 0.90 as a typical conversion range."),
        evidence=evidence,
        requirement=_requirement("As an approximation in many of the projects taken up in India, a factor "
                                 "of 0.80 - 0.90 has been used to convert financial costs of road works to economic costs.",
                                 "IRC:SP:30-2009, clause 5.6 (shadow pricing)"),
        action="Document the conversion from financial to economic costs or correct the stream and recompute the EIRR.",
        subject="Economic cost factor",
    )


ALL = [economic_viability, analysis_period, economic_cost_factor]
