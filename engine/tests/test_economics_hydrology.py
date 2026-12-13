"""Economic analysis (EC-01 to EC-03), clearance above HFL (HY-01) and pipe culvert diameter (STR-07)."""

import pytest

from dharatal.checks import code, economics, hydrology
from dharatal.checks.base import ReviewContext, fmt
from dharatal.checks.economics import case_eirr, classify_case, irr, npv
from dharatal.checks.hydrology import min_clearance_mm
from dharatal.extract.tables import records_from_table
from dharatal.models import Document, Record, Source, Table
from dharatal.pipeline import run_review
from dharatal.synth import generate

NEW_CHECKS = ("EC-01", "EC-02", "EC-03", "HY-01", "STR-07")


# ---- formulas and thresholds ----

def test_irr_is_the_rate_that_discounts_the_stream_to_zero():
    # -100 now, +110 a year later: 10%.
    assert irr([-100.0, 110.0]) == pytest.approx(10.0, abs=1e-6)
    # An annuity of 30 for five years against 100 has an IRR of about 15.24%.
    flows = [-100.0] + [30.0] * 5
    rate = irr(flows)
    assert rate == pytest.approx(15.238, abs=0.01)
    assert npv(rate / 100.0, flows) == pytest.approx(0.0, abs=1e-6)
    # Costs over two years before the benefits start.
    assert npv(irr([-60.0, -40.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0]) / 100.0,
               [-60.0, -40.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0]) == pytest.approx(0.0, abs=1e-6)


def test_irr_needs_a_stream_that_changes_sign():
    assert irr([10.0, 20.0]) is None
    assert irr([-10.0, -20.0]) is None


def test_sensitivity_cases_scale_costs_and_benefits():
    costs, benefits = [100.0, 0.0, 0.0, 0.0, 0.0, 0.0], [0.0, 30.0, 30.0, 30.0, 30.0, 30.0]
    base = case_eirr(costs, benefits)
    assert base == pytest.approx(15.238, abs=0.01)
    assert case_eirr(costs, benefits, 1.15, 1.0) < base
    assert case_eirr(costs, benefits, 1.0, 0.85) < base
    assert case_eirr(costs, benefits, 1.15, 0.85) < case_eirr(costs, benefits, 1.0, 0.85)


def test_sensitivity_case_names_are_recognised():
    assert classify_case("Base costs and base benefits") == "base"
    assert classify_case("Base Costs plus 15% and Base Benefits") == "cost"
    assert classify_case("Base Costs and Base Benefits minus 15%") == "benefit"
    assert classify_case("Cost +15% & Benefits -15%") == "both"
    assert classify_case("Scenario II") is None


def test_clearance_follows_irc5_table():
    assert min_clearance_mm(0.2) == 150
    assert min_clearance_mm(0.3) == 150
    assert min_clearance_mm(2.0) == 450
    assert min_clearance_mm(30.0) == 600
    assert min_clearance_mm(120.0) == 900
    assert min_clearance_mm(300.0) == 900
    assert min_clearance_mm(1800.0) == 1200
    assert min_clearance_mm(3500.0) == 1500


# ---- reading the tables ----

def _doc(table):
    doc = Document(id="d1", name="main_report.pdf", path="", format="pdf")
    doc.kind = "main_report"
    doc.tables = [table]
    return doc


def test_hydrology_and_economic_tables_are_read():
    hydro = Table(doc_id="d1", index=0, page=1, caption="Hydraulic particulars of bridges",
                  header=["Sl No", "Design Chainage (km)", "Type of Structure", "Design Discharge (cumecs)",
                          "HFL (m)", "Soffit Level (m)"],
                  rows=[["1", "12+340", "Minor Bridge", "420", "98.250", "99.000"]])
    kind, recs = records_from_table(_doc(hydro), hydro)
    assert kind == "hydrology"
    assert (recs[0].get("type"), recs[0].get("chainage"), recs[0].get("discharge"),
            recs[0].get("hfl"), recs[0].get("soffit_level")) == ("minor_bridge", 12340.0, 420.0, 98.25, 99.0)

    stream = Table(doc_id="d1", index=1, page=2, caption="Economic analysis",
                   header=["Year", "Economic Cost (Rs crore)", "Economic Benefits (Rs crore)", "Net Benefit (Rs crore)"],
                   rows=[["2026-27", "120.00", "0.00", "-120.00"], ["2027-28", "4.00", "30.00", "26.00"],
                         ["NPV @ 12%", "110.00", "180.00", "70.00"]])
    kind, recs = records_from_table(_doc(stream), stream)
    assert kind == "economic"
    assert [(r.get("year"), r.get("econ_cost"), r.get("econ_benefit"), r.get("net_benefit")) for r in recs] == [
        ("2026-27", 120.0, 0.0, -120.0), ("2027-28", 4.0, 30.0, 26.0)]

    cases = Table(doc_id="d1", index=2, page=2, caption="Sensitivity analysis",
                  header=["Sensitivity Case", "EIRR (%)"], rows=[["Base costs and base benefits", "15.2"]])
    kind, recs = records_from_table(_doc(cases), cases)
    assert kind == "eirr" and recs[0].get("eirr") == 15.2


# ---- the checks on hand-made records ----

def _rec(kind, rid, **attrs):
    src = Source(doc_id="d", doc_name="Main Report.pdf", page=1, table=1, row=1, caption="", snippet=rid)
    return Record(id=rid, kind=kind, doc_id="d", doc_name="Main Report.pdf", doc_kind="main_report", table=1, ltable=1,
                  row=1, attrs=attrs, sources={k: src for k in attrs} | {"_row": src}, scope="proposed")


def _stream(benefit):
    rows = [_rec("economic", "y0", year="Y0", econ_cost=100.0, econ_benefit=0.0)]
    rows += [_rec("economic", f"y{t}", year=f"Y{t}", econ_cost=1.0, econ_benefit=benefit) for t in range(1, 16)]
    return rows


def _cases(**stated):
    names = {"base": "Base costs and base benefits", "cost": "Base costs plus 15% and base benefits",
             "benefit": "Base costs and base benefits minus 15%", "both": "Base costs plus 15% and base benefits minus 15%"}
    return [_rec("eirr", k, sensitivity_case=names[k], eirr=v) for k, v in stated.items()]


def _run(check, records):
    ctx = ReviewContext(docs=[], records=records)
    check(ctx)
    return ctx


def test_viable_and_consistent_stream_raises_nothing():
    rows = _stream(20.0)
    base = round(case_eirr([r.get("econ_cost") for r in rows], [r.get("econ_benefit") for r in rows]), 1)
    assert 12.0 < base < 25.0
    stated = {k: round(case_eirr([r.get("econ_cost") for r in rows], [r.get("econ_benefit") for r in rows], cf, bf), 1)
              for k, (_, cf, bf) in economics.CASES.items()}
    ctx = _run(economics.economic_viability, rows + _cases(**stated))
    assert ctx.observations == [] and ctx.runs[0].examined == 1


def test_stated_eirr_above_the_stream_and_below_12_percent():
    rows = _stream(12.0)            # gives about 7%
    computed = case_eirr([r.get("econ_cost") for r in rows], [r.get("econ_benefit") for r in rows])
    assert 6.5 < computed < 7.5
    ctx = _run(economics.economic_viability, rows + _cases(base=15.2, cost=13.3, benefit=13.0, both=11.3))
    titles = [o.title for o in ctx.observations]
    assert len(titles) == 2 and all(o.severity == "major" for o in ctx.observations)
    assert titles[0] == f"Base-case EIRR of 15.2% is stated; the DPR's own cost and benefit stream gives {fmt(computed, 1)}%"
    assert titles[1].startswith("Project is not economically viable at the 12% threshold")


def test_missing_sensitivity_cases_are_minor():
    rows = _stream(20.0)
    base = round(case_eirr([r.get("econ_cost") for r in rows], [r.get("econ_benefit") for r in rows]), 1)
    ctx = _run(economics.economic_viability, rows + _cases(base=base))
    (obs,) = ctx.observations
    assert obs.severity == "minor"
    assert obs.title == ("EIRR is not reported for 3 sensitivity cases: costs plus 15%, benefits minus 15% "
                         "and costs plus 15% and benefits minus 15%")


@pytest.mark.parametrize("years", [1, 14, 15, 20, 21, 30])
def test_analysis_period_counts_only_years_after_last_zero_benefit(years):
    rows = [_rec("economic", f"y{i}", year=f"Y{i}", econ_benefit=0 if i in (1, 3) else 20)
            for i in range(1, years + 4)]
    ctx = _run(economics.analysis_period, rows)
    assert ctx.runs[0].examined == 1
    if 15 <= years <= 20:
        assert not ctx.observations
    else:
        (obs,) = ctx.observations
        assert obs.severity == "advisory" and "clause 2.8" in obs.requirement.ref
        assert f"{years} operating year" in obs.title
        assert [e.snippet for e in obs.evidence] == ["y3", f"y{years + 3}"]


def test_analysis_period_needs_a_construction_year_and_separate_benefits():
    for rows in ([], _stream(20)[1:], [_rec("economic", "net", net_benefit=-100)]):
        ctx = _run(economics.analysis_period, rows)
        assert not ctx.observations and ctx.runs[0].examined == 0 and ctx.runs[0].skipped_reason


@pytest.mark.parametrize("cost", [79, 79.99, 80, 85, 90, 90.01, 91, 100])
def test_cost_factor_uses_only_construction_costs(cost):
    rows = [_rec("economic", "first", year="Y1", econ_cost=-30, econ_benefit=0),
            _rec("economic", "second", year="Y2", econ_cost=-(cost - 30), econ_benefit=0),
            _rec("economic", "maintenance", year="Y3", econ_cost=25, econ_benefit=40),
            _rec("param", "civil", name="civil_cost_cr", value=100)]
    ctx = _run(economics.economic_cost_factor, rows)
    assert ctx.runs[0].examined == 1
    if 80 <= cost <= 90:
        assert not ctx.observations
    else:
        (obs,) = ctx.observations
        assert obs.severity == "advisory" and "clause 5.6" in obs.requirement.ref
        assert f"{cost / 100:.2f}" in obs.detail
        assert [e.snippet for e in obs.evidence] == ["first", "second", "civil"]


def test_cost_factor_needs_construction_costs_and_positive_civil_cost():
    civil = _rec("param", "civil", name="civil_cost_cr", value=100)
    zero = _rec("param", "zero", name="civil_cost_cr", value=0)
    missing = _rec("economic", "missing", year="Y0", econ_benefit=0)
    for rows in ([civil], _stream(20), _stream(20) + [zero], [missing, civil], _stream(20)[1:] + [civil]):
        ctx = _run(economics.economic_cost_factor, rows)
        assert not ctx.observations and ctx.runs[0].examined == 0 and ctx.runs[0].skipped_reason


def test_low_clearance_is_flagged_and_existing_bridges_are_left_alone():
    low = _rec("hydrology", "h1", type="minor_bridge", chainage=12340.0, discharge=420.0, hfl=98.25, soffit_level=99.0)
    fine = _rec("hydrology", "h2", type="minor_bridge", chainage=15000.0, discharge=120.0, hfl=98.0, soffit_level=99.0)
    old = _rec("hydrology", "h3", type="minor_bridge", chainage=18000.0, discharge=420.0, hfl=98.0, soffit_level=98.2)
    old.scope = "existing"
    ctx = _run(hydrology.clearance_above_hfl, [low, fine, old])
    (obs,) = ctx.observations
    assert ctx.runs[0].examined == 2
    assert obs.severity == "major" and obs.chainage == 12340.0
    assert obs.title == ("Soffit of the minor bridge at 12+340 is 750 mm above the HFL; IRC:5 requires 1,200 mm "
                         "for a design discharge of 420 cumecs")


def test_small_new_pipe_culvert_is_flagged_by_the_rule_pack():
    pipe = _rec("structure", "p1", type="pipe_culvert", chainage=11000.0, span_text="1 x 0.9 m dia", pipe_dia_m=0.9)
    pipe.doc_kind = "schedule_b"
    good = _rec("structure", "p2", type="pipe_culvert", chainage=13000.0, span_text="1 x 1.2 m dia", pipe_dia_m=1.2)
    old = _rec("structure", "p3", type="pipe_culvert", chainage=15000.0, span_text="1 x 0.9 m dia", pipe_dia_m=0.9)
    old.scope = "existing"
    ctx = _run(code.code_compliance, [pipe, good, old])
    flagged = [o for o in ctx.observations if o.check_id == "STR-07"]
    run = next(r for r in ctx.runs if r.check_id == "STR-07")
    assert run.examined == 2 and len(flagged) == 1
    assert flagged[0].title == ("The new pipe culvert at 11+000 has pipes of 900 mm diameter. "
                                "New pipe culverts need a diameter of at least 1,200 mm.")
    assert flagged[0].evidence[0].label.startswith("Pipe diameter")


# ---- the synthetic package ----

@pytest.fixture(scope="module")
def reviews(tmp_path_factory):
    out = {}
    for seeded in (False, True):
        folder = tmp_path_factory.mktemp("seeded" if seeded else "clean")
        truth = generate(str(folder), seed=7, seeded=seeded)["errors"]
        out[seeded] = (truth, run_review(str(folder)))
    return out


def test_seeded_errors_are_found(reviews):
    truth, result = reviews[True]
    by = {}
    for o in result["observations"]:
        by.setdefault(o["check_id"], []).append(o)
    s42, s43, s44 = (next(e for e in truth if e["id"] == i) for i in ("S42", "S43", "S44"))
    assert by["EC-01"][0]["title"] == ("Base-case EIRR of 15.2% is stated; the DPR's own cost and benefit stream "
                                       "gives 11.4%")
    assert any("not economically viable" in o["title"] for o in by["EC-01"])
    (period,) = by["EC-02"]
    assert "30 operating years" in period["title"]
    assert all(e["page"] and e["row"] for e in period["evidence"])
    assert next(e["expect"] for e in truth if e["id"] == "S62") == ["EC-02", "EC-01"]
    (factor,) = by["EC-03"]
    assert "above 0.90" in factor["title"] and "factor of 1.00" in factor["detail"]
    assert next(e["expect"] for e in truth if e["id"] == "S63") == ["EC-03", "EC-01"]
    assert all(e["doc_kind"] == "main_report" and e["page"] for e in factor["evidence"])
    assert len(factor["evidence"]) == 4
    (hfl,) = by["HY-01"]
    assert hfl["chainage"] == s43["chainage"] and "600 mm above the HFL" in hfl["title"]
    assert hfl["evidence"][0]["doc_kind"] == "main_report"
    (pipe,) = by["STR-07"]
    assert pipe["chainage"] == s44["chainage"] and "900 mm" in pipe["title"]
    assert "schedule_b" in {e["doc_kind"] for e in pipe["evidence"]}
    assert s42["expect"] == ["EC-01"]


def test_consistent_package_raises_nothing_from_the_new_checks(reviews):
    _, result = reviews[False]
    assert not [o for o in result["observations"] if o["check_id"] in NEW_CHECKS]
    runs = {c["check_id"]: c for c in result["checks"]}
    assert runs["EC-01"]["examined"] == runs["EC-02"]["examined"] == runs["EC-03"]["examined"] == 1
    assert runs["HY-01"]["examined"] >= 5
    assert runs["STR-07"]["examined"] >= 20


@pytest.mark.parametrize("corrected, remaining", [("S62", "EC-03"), ("S63", "EC-02")])
def test_economic_seeds_can_be_corrected_independently(tmp_path, corrected, remaining):
    generate(str(tmp_path), skip={"S42", corrected})
    result = run_review(str(tmp_path))
    assert [o["check_id"] for o in result["observations"] if o["check_id"].startswith("EC-")] == [remaining]
