"""Synthetic DPR packages with known, seeded errors.

``generate`` writes a complete package. With ``seeded=False`` the package is
clean and a correct reviewer must report nothing. With ``seeded=True`` each
entry of ``truth.json`` is one deliberate error and the check expected to
find it.
"""

from __future__ import annotations

import copy
import json
import os
import re
from typing import Any, Callable

from .design import (
    ECON_EIRR, ECON_YEARS, FOREST_START, RESERVE_START, TANK_BRIDGE, boq_total, build_boq, build_design, economic_stream,
    hydrology, pcu, stated_eirr,
)
from .writer import FILES, write_package

ALL_VIEWS = list(FILES)


def _find(view: dict[str, Any], kind: str, nth: int = 0) -> dict[str, Any]:
    return [s for s in view["structures"] if s["type"] == kind][nth]


def _everywhere(views: dict[str, dict], fn: Callable[[dict], None]) -> None:
    for v in views.values():
        fn(v)


def seed_errors(views: dict[str, dict[str, Any]], skip: set[str] | None = None) -> list[dict[str, Any]]:
    """Apply every seeded error to the document views. Returns the answer key.

    ``skip`` names errors to leave out, as if the consultant had corrected
    them in a resubmission. The changes are applied to copies first, so a
    skipped error leaves the views untouched.
    """
    skip = skip or set()
    truth: list[dict[str, Any]] = []
    snapshots: list[tuple[int, dict[str, dict[str, Any]]]] = []

    def checkpoint() -> None:
        snapshots.append((len(truth), copy.deepcopy(views)))

    def settle() -> None:
        """Undo the last block if its error is to be skipped."""
        n, before = snapshots.pop()
        if any(t["id"] in skip for t in truth[n:]):
            del truth[n:]
            for k in views:
                views[k] = before[k]

    def add(mid: str, expect: list[str], doc: str, what: str, chainage: float | None = None, hint: str = "") -> None:
        truth.append({"id": mid, "expect": expect, "document": doc, "what": what, "chainage": chainage, "hint": hint})


    # ---- changes to the design itself (every document agrees, the ground does not) ----
    if "S34" not in skip:
        views["main_report"]["omit_forest"] = True
        add("S34", ["GT-05"], "main_report", "Forest crossing omitted from the environmental assessment", FOREST_START)
    if "S35" not in skip:
        views["main_report"]["omit_wildlife"] = True
        add("S35", ["GT-06"], "main_report", "No wildlife clearance discussion for a sanctuary within 1 km", RESERVE_START)
    if "S36" not in skip:
        for view in views.values():
            view["structures"] = [s for s in view["structures"] if s["ch"] != TANK_BRIDGE]
            view["boq"] = build_boq(view)
        add("S36", ["GT-07"], "all", "Bridge across an irrigation tank omitted from every volume", TANK_BRIDGE)

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    rivers = [s for s in b["structures"] if s["type"] == "minor_bridge" and not s["name"]]
    river = rivers[-1]
    _everywhere(views, lambda v: v.__setitem__("structures", [s for s in v["structures"] if s["ch"] != river["ch"]]))
    _everywhere(views, lambda v: v.__setitem__("existing", [e for e in v["existing"] if e["ch"] != river["ch"]]))
    add("S26", ["GT-01"], "all", "Bridge at a river crossing left out of every document", river["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    stream = _find(b, "box_culvert", 1)
    _everywhere(views, lambda v: v.__setitem__("structures", [s for s in v["structures"] if s["ch"] != stream["ch"]]))
    _everywhere(views, lambda v: v.__setitem__("existing", [e for e in v["existing"] if e["ch"] != stream["ch"]]))
    add("S27", ["GT-01"], "all", "Culvert at a stream crossing left out of every document", stream["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    junction = next(j for j in b["junctions"] if j["road"].startswith("SH"))
    _everywhere(views, lambda v: v.__setitem__("junctions", [j for j in v["junctions"] if j["ch"] != junction["ch"]]))
    add("S28", ["GT-03"], "all", "Junction with a classified road left out of every document", junction["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    long_bridge = _find(b, "minor_bridge", 0)

    def lengthen(v: dict) -> None:
        s = next(x for x in v["structures"] if x["ch"] == long_bridge["ch"])
        s["n"], s["span"], s["length"] = 3, 25.0, 75.0

    _everywhere(views, lengthen)
    add("S22", ["STR-04"], "all", "75 m bridge listed as a minor bridge in every document", long_bridge["ch"])
    settle()

    # ---- arithmetic errors ----
    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    t = b["tcs"][2]
    t["length_print"] = (t["to"] - t["from"]) + 150
    add("S01", ["AR-01"], "schedule_b", "Length of a cross-section stretch does not equal end minus start", t["from"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    t = b["tcs"][5]
    t["from"] += 120
    add("S02", ["AR-02"], "schedule_b", "120 m gap between two cross-section stretches", t["from"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    c["subtotal_delta"] = {"D": 250000.0}
    add("S03", ["AR-03"], "cost_estimate", "Sub-total of BOQ section D does not equal the sum of its items", hint="total amount")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    item = c["boq"][2]["items"][1]
    item["amount"] = round(item["amount"] * 1.1, 2)
    add("S04", ["AR-04"], "cost_estimate", "BOQ amount is not quantity x rate (item C.2)", hint="Wet Mix Macadam")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    dup = dict(c["boq"][8]["items"][2])
    dup["no"] = "I.5"
    c["boq"][8]["items"].append(dup)
    add("S05", ["AR-05"], "cost_estimate", "BOQ item repeated with the same rate (item I.3 as I.5)", hint="Retro-reflective")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    s = _find(b, "minor_bridge", 1)
    s["length_print"] = s["length"] + 10
    add("S06", ["AR-06"], "schedule_b", "Bridge length does not equal spans x span length", s["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    c["error_sections"] = {"H"}
    add("S07", ["AR-07"], "cost_estimate", "#REF! error cell in the abstract of cost", hint="Abstract")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    s = _find(m, "pipe_culvert", 9)
    wrong = s["ch"] - 4500
    s["ch"] = wrong
    add("S08", ["AR-08", "XD-02"], "main_report", "Culvert chainage mistyped, out of sequence", wrong)
    settle()
    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]

    # ---- cross-document errors ----
    views["schedule_a"]["length_km_text"] = views["schedule_a"]["length_m"] / 1000 + 0.4
    add("S09", ["XD-01"], "schedule_a", "Project length differs between Schedule A and the other volumes", hint="Project length")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    views["schedule_d"]["bc_mm_text"] = 50
    add("S10", ["XD-01"], "schedule_d", "BC thickness is 50 mm in Schedule D and 40 mm elsewhere", hint="(BC) thickness")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    s = _find(m, "lvup", 1)
    m["structures"] = [x for x in m["structures"] if x is not s]
    add("S11", ["XD-02"], "main_report", "Underpass missing from the Main Report list", s["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    extra = {"type": "box_culvert", "ch": 19350, "n": 1, "span": 4.0, "height": 3.0, "width": 12.5, "length": 4.0, "name": ""}
    c["structures"] = sorted(c["structures"] + [extra], key=lambda x: x["ch"])
    add("S12", ["XD-02"], "cost_estimate", "Culvert in the estimate that is in no schedule", extra["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    s = _find(c, "major_bridge", 0)
    s["n"] -= 1
    s["length"] = round(s["n"] * s["span"], 2)
    add("S13", ["XD-03"], "cost_estimate", "Span arrangement of a major bridge differs in the estimate", s["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    s = _find(m, "lvup", 0)
    s["type"] = "svup"
    add("S14", ["XD-03"], "main_report", "Underpass is an LVUP in Schedule B and an SVUP in the Main Report", s["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    b["count_override"] = {"pipe_culvert": sum(1 for x in b["structures"] if x["type"] == "pipe_culvert") + 1}
    add("S15", ["XD-04"], "schedule_b", "Summary count of pipe culverts is one more than the list", hint="pipe culvert")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    m["prose_count_override"] = {"box_culvert": sum(1 for x in b["structures"] if x["type"] == "box_culvert") + 2}
    add("S16", ["XD-04"], "main_report", "Executive summary states two more box culverts than Schedule B lists", hint="box culvert")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    m["tcs"][3]["to"] += 200
    m["tcs"][4]["from"] += 200
    add("S17", ["XD-05"], "main_report", "Cross-section lengths differ between the Main Report and Schedule B", hint="cross-section TCS")
    settle()

    # ---- code compliance ----
    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    cr["curves"][6]["radius"] = 180
    add("S18", ["GEO-01"], "curve_report", "Curve radius of 180 m, below the absolute minimum", cr["curves"][6]["ch"])
    settle()
    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    cr["curves"][14]["e"] = 8.0
    # Above the desirable minimum radius 8% also breaks the 5% limit of GEO-13.
    add("S19", ["GEO-05"] + (["GEO-13"] if cr["curves"][14]["radius"] > 400 else []), "curve_report",
        "Superelevation of 8%", cr["curves"][14]["ch"])
    settle()
    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    cr["gradients"][9]["grade"] = 4.2
    add("S20", ["GEO-07"], "curve_report", "Gradient of 4.2%", cr["gradients"][9]["from"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    s = _find(b, "vup", 0)
    s["vc"] = 5.0
    add("S21", ["STR-01"], "schedule_b", "VUP vertical clearance of 5.0 m", s["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    m["design_life_text"] = 15
    add("S29", ["PAR-03"], "main_report", "Pavement design life of 15 years", hint="design life")
    settle()

    # ---- design traffic (IRC:37) ----
    checkpoint()
    m = views["main_report"]
    m["traffic"] = {**m["traffic"], "vdf": 4.5}
    add("S40", ["TR-01"], "main_report", "Design traffic of 30 msa is below the 54 msa its own inputs give", hint="design traffic")
    settle()

    checkpoint()
    m = views["main_report"]
    m["traffic"] = {**m["traffic"], "ldf": 0.5}
    add("S41", ["TR-02"], "main_report", "Lane distribution factor of 0.5 used for a divided four-lane road", hint="lane distribution")
    settle()

    # ---- sight distance on a crest (IRC:SP:23, IRC:SP:84) ----
    checkpoint()
    cr = views["curve_report"]
    crest = max((c for c in cr["vcurves"] if c["g1"] > c["g2"]), key=lambda c: c["g1"] - c["g2"])
    crest["length"] = 60
    add("S48", ["GEO-11"], "curve_report", "Crest vertical curve of 60 m, too short for the stopping sight distance", crest["ch"])
    settle()

    # ---- granular sub-base below 150 mm (IRC:37-2018 clause 7.2.2), before the economic stream reads the cost ----
    checkpoint()

    def thin_subbase(v: dict[str, Any]) -> None:
        # The layer table, the report text and the BOQ line all say 125 mm, so the volumes still agree.
        old = next(x["mm"] for x in v["layers"] if x["layer"].startswith("Granular Sub-Base"))
        v["layers"] = [{**x, "mm": 125} if x["layer"].startswith("Granular Sub-Base") else x for x in v["layers"]]
        for sec in v.get("boq", []):
            for item in sec["items"]:
                if item["desc"].startswith("Granular Sub-Base"):
                    item["desc"] = item["desc"].replace(f"{old} mm", "125 mm")
                    item["qty"] = round(item["qty"] * 125 / old)
                    item["amount"] = round(item["qty"] * item["rate"], 2)

    _everywhere(views, thin_subbase)
    add("S58", ["PV-02"], "all", "Granular sub-base of 125 mm in every volume", hint="GSB")
    settle()

    # ---- economic viability (IRC:SP:30) ----
    # Build one stream so the period, cost factor and EIRR can be corrected independently.
    econ = views["main_report"]["economics"]
    target, years = ECON_EIRR, ECON_YEARS
    if "S42" not in skip:
        target = 11.4
        add("S42", ["EC-01"], "main_report", "Base-case EIRR of 15.2% stated; the cost and benefit stream gives 11.4%", hint="EIRR")
    if "S62" not in skip:
        years = 30
        add("S62", ["EC-02", "EC-01"], "main_report", "Economic analysis extended to 30 operating years", hint="operating years")
    if "S63" not in skip:
        econ["capital_cr"] = round(boq_total(views["main_report"]["boq"]) / 1e7, 2)
        add("S63", ["EC-03", "EC-01"], "main_report", "Economic cost factor of 1.00 applied to civil cost", hint="cost factor")
    econ.update(economic_stream(econ["capital_cr"], target=target, operating_years=years))
    if "S42" in skip:
        econ["stated"] = stated_eirr(econ)

    # ---- clearance above HFL (IRC:5) ----
    checkpoint()
    m = views["main_report"]
    bridge = _find(m, "major_bridge", 0)
    q, hfl, _ = hydrology(bridge)
    m["soffit_override"] = {bridge["ch"]: round(hfl + 0.6, 3)}
    add("S43", ["HY-01"], "main_report", f"Major bridge soffit 0.6 m above HFL; {q} cumecs needs 1.2 m", bridge["ch"])
    settle()

    # ---- pipe culvert diameter (IRC:SP:84) ----
    checkpoint()
    pipe_ch = [x for x in views["schedule_b"]["structures"] if x["type"] == "pipe_culvert"][6]["ch"]

    def narrow(v: dict) -> None:
        s = [x for x in v["structures"] if x["type"] == "pipe_culvert"][6]
        s["span"] = 0.9
        s["length"] = round(s["n"] * s["span"], 2)

    _everywhere(views, narrow)
    add("S44", ["STR-07"], "schedule_b", "New pipe culvert of 900 mm diameter", pipe_ch)
    settle()

    # ---- traffic count and capacity (IRC:64, IRC:SP:84) ----
    checkpoint()
    station = views["main_report"]["traffic_counts"][0]
    station["pcu_print"] = round(pcu(station["counts"]) * 1.08)
    add("S45", ["TR-03"], "main_report", "PCU total of one traffic count station overstated by 8%", station["ch"], hint="PCU")
    settle()

    checkpoint()
    m = views["main_report"]
    m["projection"] = {**m["projection"], "design_pcu": round(m["projection"]["base_pcu"] * 3.7)}
    add("S46", ["TR-04"], "main_report", "Design-year traffic above the six-lane warrant of the proposed four lanes", hint="six lanes")
    settle()

    # ---- grade separation at a State Highway (IRC:SP:84 clause 2.13.2) ----
    checkpoint()
    gs = [j for j in views["schedule_b"]["junctions"] if j["type"] == "Grade separated (VOP)"]
    target = gs[-1]["ch"]

    def at_grade(v: dict) -> None:
        for j in v["junctions"]:
            if j["ch"] == target:
                j["type"] = "Major junction (at grade)"

    _everywhere(views, at_grade)
    add("S49", ["GT-08"], "all", "State Highway crossing provided as an at-grade junction", target)
    settle()

    # ---- median openings too close (IRC:SP:84 clause 2.14.1) ----
    checkpoint()
    b = views["schedule_b"]
    # Move one opening back to 1.2 km after the one before it: that pair is too close, and the
    # gap to the next one only grows, so exactly one pair breaks the rule.
    moved = b["medians"][4]
    moved["ch"] = b["medians"][3]["ch"] + 1200
    add("S50", ["MO-01"], "schedule_b", "Median opening 1.2 km from the previous one in open country", moved["ch"])
    settle()

    # ---- pedestrian crossing near a school (IRC:SP:84 clause 2.13.4) ----
    checkpoint()
    school_svup = [x for x in views["schedule_b"]["structures"] if x["type"] == "svup"][-1]["ch"]
    _everywhere(views, lambda v: v.__setitem__("structures", [x for x in v["structures"]
                                                              if not (x["type"] == "svup" and x["ch"] == school_svup)]))
    add("S51", ["GT-09"], "all", "SVUP beside a school left out of every document", school_svup)
    settle()

    # ---- grade changes too close (IRC:SP:84 clause 2.9.6.1) ----
    checkpoint()
    cr = views["curve_report"]
    g = cr["gradients"][4]
    short = {"from": g["to"] - 100, "to": g["to"], "grade": round(g["grade"] - 0.8 if g["grade"] > 0 else g["grade"] + 0.8, 1)}
    g["to"] = short["from"]
    cr["gradients"].insert(5, short)
    add("S52", ["GEO-12"], "curve_report", "A 100 m stretch at its own grade between two grade changes", short["from"])
    settle()

    # ---- village road too near an intersection (IRC:SP:84 clause 2.12.1) ----
    checkpoint()
    js = views["schedule_b"]["junctions"]
    # 1.5 km after a junction whose next neighbour is far away, so the new one is near only that one.
    near = next(a["ch"] + 1500 for a, b in zip(js, js[1:]) if b["ch"] - a["ch"] >= 4500)
    _everywhere(views, lambda v: v.__setitem__("junctions", sorted(
        v["junctions"] + [{"ch": near, "type": "Minor junction (at grade)", "road": "Village road"}], key=lambda j: j["ch"])))
    add("S53", ["JN-01"], "all", "Village road junction 1.5 km from a major junction", near)
    settle()

    # ---- pavement inputs below the IRC:37 floors ----
    checkpoint()
    m = views["main_report"]
    m["traffic"] = {**m["traffic"], "growth": 4.0}
    add("S54", ["TR-05"], "main_report", "Commercial traffic growth of 4% a year used for the design traffic", hint="growth")
    settle()

    checkpoint()
    _everywhere(views, lambda v: v.__setitem__("cbr", 4))
    add("S55", ["TR-06"], "main_report", "Pavement designed on a subgrade CBR of 4% for more than 450 CVPD", hint="CBR")
    settle()

    checkpoint()
    views["main_report"]["traffic"]["count_days"] = "three"
    add("S60", ["TR-07"], "main_report", "Traffic volume counts carried out for three days", hint="traffic count")
    settle()

    # Keep the classified count and base-year statement in agreement without changing CVPD or S46.
    checkpoint()
    m = views["main_report"]
    counts = max(m["traffic_counts"], key=lambda st: pcu(st["counts"]))["counts"]
    # Cars add one PCU each. A two-wheeler supplies the last half PCU when needed.
    cars, half = divmod(32_000 - pcu(counts), 1)
    counts["car"] += int(cars)
    counts["two_wheeler"] += int(2 * half)
    m["projection"]["base_pcu"] = 32_000
    add("S61", ["STR-08"], "main_report", "Base-year traffic of 32,000 PCU per day without six-lane provision for new bridges")
    settle()

    # ---- completeness ----
    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    m["omit_chapters"] = {"10 Road Safety Audit"}
    add("S23", ["CP-01"], "all", "No Road Safety Audit in the submission", hint="Road Safety Audit")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    pipes = [x for x in b["structures"] if x["type"] == "pipe_culvert"]
    b["blank_spans"] = {pipes[3]["ch"], pipes[4]["ch"]}
    add("S24", ["CP-03"], "schedule_b", "Span arrangement left blank for two culverts", pipes[3]["ch"])
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    m["placeholder"] = True
    add("S25", ["CP-04"], "main_report", "Broken cross-reference text left in the report", hint="placeholder")
    settle()

    checkpoint()
    b, m, c, cr = views["schedule_b"], views["main_report"], views["cost_estimate"], views["curve_report"]
    views["schedule_c"]["extra_text_c"] = " The toll plaza shall follow the layout adopted on NH-48 for this purpose."
    add("S30", ["XD-07"], "schedule_c", "Another highway's number left in the text", hint="NH-48")
    settle()
    # ---- quantity take-off (the BOQ against the pavement design) ----
    checkpoint()
    c = views["cost_estimate"]
    gsb = c["boq"][2]["items"][0]
    gsb["desc"] = re.sub(r"\d+ mm", "150 mm", gsb["desc"])
    add("S31", ["QT-01"], "cost_estimate", "BOQ describes GSB as 150 mm against 200 mm in the pavement design", hint="Granular Sub-Base")
    settle()

    checkpoint()
    c = views["cost_estimate"]
    dbm = c["boq"][3]["items"][2]
    dbm["qty"] = round(dbm["qty"] * 0.85)
    dbm["amount"] = round(dbm["qty"] * dbm["rate"], 2)
    add("S32", ["QT-02"], "cost_estimate", "DBM quantity 15% short of the area the BC covers", hint="Dense Bituminous Macadam")
    settle()

    checkpoint()
    c = views["cost_estimate"]
    prime = c["boq"][3]["items"][0]
    prime["qty"] = round(prime["qty"] * 0.6)
    prime["amount"] = round(prime["qty"] * prime["rate"], 2)
    add("S33", ["QT-03"], "cost_estimate", "Prime coat area 40% short of the base it seals", hint="Prime coat")
    settle()

    # ---- right of way and acquisition ----
    checkpoint()
    stretch = views["schedule_a"]["right_of_way"][2]
    stretch["proposed"] = 40
    add("S37", ["LA-01"], "schedule_a", "Proposed ROW of 40 m cannot fit the 45 m formation", stretch["from"])
    settle()

    checkpoint()
    missing = views["schedule_a"]["right_of_way"].pop(6)
    add("S38", ["LA-02"], "schedule_a", "A stretch is missing from the ROW schedule", missing["from"])
    settle()

    checkpoint()
    land = views["schedule_a"]["land"][1]
    land["area"] *= 1.5
    add("S39", ["LA-03"], "schedule_a", "Acquisition area overstated by 50% on one stretch", land["from"])
    settle()
    # ---- superelevation, shoulders, granular layers and median opening length ----
    checkpoint()
    cr = views["curve_report"]
    flat = next(c for i, c in enumerate(cr["curves"]) if c["radius"] >= 600 and i not in (6, 14))
    flat["e"] = 6.0
    add("S56", ["GEO-13"], "curve_report", f"Superelevation of 6% on a curve of {flat['radius']} m radius", flat["ch"])
    settle()

    checkpoint()
    views["schedule_b"]["paved_shoulder_m"] = 1.5
    add("S57", ["PAR-04"], "schedule_b", "Paved shoulders of 1.5 m on a four-lane highway", hint="paved shoulder")
    settle()


    checkpoint()
    long_one = views["schedule_b"]["medians"][2]
    long_one["length"] = 35
    add("S59", ["MO-02"], "schedule_b", "Median opening 35 m long", long_one["ch"])
    settle()

    # ---- drawings against the schedules ----
    checkpoint()
    dr = views["drawings"]
    drawn = [x for x in dr["structures"] if x["type"] == "minor_bridge" and x["n"] >= 2][0]
    drawn["n"], drawn["span"] = drawn["n"] + 1, round(drawn["length"] / (drawn["n"] + 1), 1)
    add("S64", ["XD-03"], "drawings", "Span arrangement in the GAD differs from Schedule B", drawn["ch"])
    settle()

    checkpoint()
    dr = views["drawings"]
    pipes = sorted(x["ch"] for x in dr["structures"] if x["type"] == "pipe_culvert")
    gaps = [(b - a, a) for a, b in zip(pipes, pipes[1:])]
    width, after = max(gaps)
    drawn_only = {"type": "pipe_culvert", "ch": round(after + width / 2), "n": 1, "span": 1.2, "width": 12.5, "name": ""}
    dr["structures"] = sorted(dr["structures"] + [drawn_only], key=lambda x: x["ch"])
    add("S65", ["XD-02"], "drawings", "Pipe culvert drawn on a plan and profile sheet but missing from Schedule B", drawn_only["ch"])
    settle()

    return truth


def generate(out_dir: str, seed: int = 7, seeded: bool = True, skip: set[str] | None = None) -> dict[str, Any]:
    design = build_design(seed)
    # Map features are independent of the submission. Keep them out of the error snapshots.
    layer = design.pop("layer")
    views = {k: copy.deepcopy(design) for k in ALL_VIEWS}
    truth = seed_errors(views, skip) if seeded else []
    write_package(views, out_dir)
    project = {
        "name": design["name"] + (" (with seeded errors)" if seeded else " (clean)"),
        "nh_number": design["nh"],
        "lanes": design["lanes"],
        "terrain": "plain_rolling",
        "synthetic": True,
    }
    with open(os.path.join(out_dir, "project.json"), "w", encoding="utf-8") as fh:
        json.dump(project, fh, indent=2)
    with open(os.path.join(out_dir, "ground_layer.json"), "w", encoding="utf-8") as fh:
        json.dump(layer, fh, separators=(",", ":"))
    with open(os.path.join(out_dir, "truth.json"), "w", encoding="utf-8") as fh:
        json.dump({"seed": seed, "seeded": seeded, "errors": truth}, fh, indent=2)
    return {"project": project, "errors": truth, "out_dir": out_dir}
