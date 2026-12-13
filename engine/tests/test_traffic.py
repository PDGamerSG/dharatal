"""Design traffic (IRC:37-2018), PCU totals of the traffic count (IRC:64-1990) and lanes against capacity."""

import json

from dharatal.checks.base import ReviewContext
from dharatal.checks.traffic import (
    FOUR_LANE_DSV, LDF_BY_LANES, PCU_FACTORS, TWO_LANE_DSV, count_duration, cumulative_msa, lane_capacity, pcu_totals,
)
from dharatal.extract.tables import table_roles
from dharatal.models import Document, Page, Record, Source, Table
from dharatal.pipeline import extract_records, run_review
from dharatal.synth import generate


def test_formula_matches_irc37():
    # 1,325 CVPD each way, 5% growth, 20 years, LDF 0.75, VDF 2.5: about 30 msa.
    assert round(cumulative_msa(2650, 5.0, 20, 0.75, 2.5, divided=True), 1) == 30.0
    # A single carriageway counts both directions on the design lane.
    assert round(cumulative_msa(2650, 5.0, 20, 0.50, 2.5, divided=False), 1) == 40.0
    assert LDF_BY_LANES[4] == 0.75 and LDF_BY_LANES[2] == 0.50


def _review(folder):
    p = json.load(open(folder / "project.json"))
    return run_review(str(folder), particulars={"nh_number": p["nh_number"], "lanes": 4, "terrain": "plain_rolling"})


def test_seeded_traffic_errors_are_found(tmp_path):
    generate(str(tmp_path), seed=7)
    by = {}
    for o in _review(tmp_path)["observations"]:
        by.setdefault(o["check_id"], []).append(o)
    assert "below the 54 msa" in by["TR-01"][0]["title"]
    assert by["TR-01"][0]["severity"] == "major"
    assert "0.5 is used; IRC:37 sets 0.75" in by["TR-02"][0]["title"]
    (duration,) = by["TR-07"]
    assert duration["severity"] == "major" and "3 days" in duration["title"]
    assert "for three days" in duration["evidence"][0]["snippet"]
    pcu = by["TR-03"]
    assert len(pcu) == 1 and pcu[0]["severity"] == "major" and pcu[0]["chainage"] == 8400
    assert pcu[0]["title"].startswith("Traffic count at TVC-1 (Ch. 8+400) totals ") and "PCU (8% more)" in pcu[0]["title"]
    lanes = by["TR-04"]
    assert len(lanes) == 1 and lanes[0]["severity"] == "major"
    assert "above the 60,000 PCU per day at which a four-lane road is to be widened to six lanes" in lanes[0]["title"]


def test_consistent_traffic_raises_nothing(tmp_path):
    generate(str(tmp_path), seed=7, seeded=False)
    result = _review(tmp_path)
    assert not [o for o in result["observations"] if o["check_id"] in ("TR-01", "TR-02", "TR-03", "TR-04")]
    runs = {c["check_id"]: c for c in result["checks"]}
    assert runs["TR-01"]["examined"] == 1 and runs["TR-02"]["examined"] == 1
    assert runs["TR-07"]["examined"] == 1 and runs["TR-07"]["flagged"] == 0
    # Three count stations, each with a vehicle total and a PCU total; one design-year projection.
    assert runs["TR-03"]["examined"] == 6 and runs["TR-04"]["examined"] == 1


# ---- TR-03: PCU totals of a classified count ----

def test_pcu_factors_follow_irc64_table_1():
    assert PCU_FACTORS["two_wheeler"] == (0.5, 0.5) and PCU_FACTORS["car"] == (1.0, 1.0)
    assert PCU_FACTORS["three_wheeler"] == (1.0, 1.0) and PCU_FACTORS["lcv"] == (1.5, 1.5)
    assert PCU_FACTORS["bus"] == PCU_FACTORS["truck"] == (3.0, 3.0)
    assert PCU_FACTORS["mav"] == PCU_FACTORS["tractor_trailer"] == (4.5, 4.5)
    assert PCU_FACTORS["cycle"] == (0.5, 0.5) and PCU_FACTORS["cycle_rickshaw"] == (2.0, 2.0)
    assert PCU_FACTORS["hand_cart"] == (3.0, 3.0) and PCU_FACTORS["horse_drawn"] == (4.0, 4.0)
    assert PCU_FACTORS["bullock_cart"] == (6.0, 8.0)


COUNT_HEADER = ["Sl No", "Count Station", "Chainage (km)", "2W", "Auto Rickshaw", "Car/Jeep/Van/Taxi", "Mini Bus",
                "LCV", "2-Axle Truck", "3-Axle Truck", "MAV (4-6 Axle)", "Cycle", "Total (Nos.)", "Total PCU"]


def _count(rows, header=COUNT_HEADER):
    doc = Document("main_report", "main_report.pdf", "", "pdf", kind="main_report")
    doc.tables.append(Table("main_report", 0, header, rows, page=12, caption="Table 3.2: Classified traffic volume count"))
    records, _ = extract_records([doc])
    ctx = ReviewContext([doc], records)
    pcu_totals(ctx)
    return ctx


def test_count_columns_are_read_as_vehicle_classes():
    # 1000 x 0.5 + 200 + 3000 + 100 x (1.5 to 3) + 300 x 1.5 + (400 + 100) x 3 + 50 x 4.5 + 100 x 0.5
    ctx = _count([["1", "Km 12", "12+000", "1,000", "200", "3,000", "100", "300", "400", "100", "50", "100", "5,250", "6,075"]])
    (rec,) = ctx.of_kind("traffic_count")
    assert rec.get("station") == "Km 12" and rec.get("chainage") == 12000
    assert rec.get("veh:truck:8") == 400 and rec.get("veh:truck:9") == 100 and rec.get("veh:mav:10") == 50
    assert rec.get("total_vehicles") == 5250 and rec.get("total_pcu") == 6075
    assert not ctx.observations and ctx.runs[0].examined == 2


def test_mini_bus_carries_both_ends_of_its_factor():
    # The same row with each mini bus at 3.0 PCU (6,225) is also accepted; 6,500 is not.
    row = ["1", "Km 12", "12+000", "1,000", "200", "3,000", "100", "300", "400", "100", "50", "100", "5,250"]
    assert not _count([row + ["6,225"]]).observations
    (obs,) = _count([row + ["6,500"]]).observations
    assert obs.check_id == "TR-03" and obs.severity == "major"
    assert obs.title == "Traffic count at Km 12 (Ch. 12+000) totals 6,500 PCU per day; its vehicle counts give 6,225 PCU (4.4% more)"
    assert "100 mini buses x 3" in obs.detail and obs.requirement.ref.startswith("IRC:64-1990")


def test_vehicle_total_must_equal_the_classes():
    row = ["1", "Km 12", "12+000", "1,000", "200", "3,000", "100", "300", "400", "100", "50", "100", "5,350", "6,075"]
    (obs,) = _count([row]).observations
    assert obs.severity == "major"
    assert obs.title == "Traffic count at Km 12 (Ch. 12+000) totals 5,350 vehicles per day; its classes add up to 5,250"
    assert "9 vehicle-class columns" in obs.detail


def test_unknown_vehicle_column_is_not_guessed():
    header = COUNT_HEADER[:-2] + ["Hand Pulled Thela", "Total (Nos.)", "Total PCU"]
    ctx = _count([["1", "Km 12", "12+000", "1,000", "200", "3,000", "100", "300", "400", "100", "50", "100", "40", "5,290", "9,999"]],
                 header)
    assert not ctx.observations and ctx.runs[0].examined == 0
    assert "Hand Pulled Thela" in ctx.runs[0].skipped_reason


def test_vehicle_words_do_not_change_other_tables():
    # Without vehicle-class columns and a total, a heading such as "Bus Bay" keeps its ordinary role.
    table = Table("x", 0, ["Sl No", "Chainage (km)", "Facility", "Side"], [["1", "4+200", "Bus Bay", "LHS"]])
    assert table_roles(table) == ["sl", "chainage", "facility", "side"]
    table = Table("x", 0, ["Car", "Bus", "Truck", "Remarks"], [["1", "2", "3", "x"]])
    assert table_roles(table)[-1] == "remarks" and not any(r and r.startswith("veh:") for r in table_roles(table))


# ---- TR-04: lanes against the design-year traffic ----

def _param(name, value, n=1):
    src = Source("main_report", "main_report.pdf", "main_report", page=14, snippet=f"{value:,} PCU per day")
    return Record(f"p{n}", "param", "main_report", "main_report.pdf", "main_report",
                  attrs={"name": name, "value": float(value)}, sources={"_row": src, "value": src})


def _capacity(design, lanes=4, terrain="plain_rolling", base=None):
    records = [_param("traffic_design_pcu", design)]
    if base:
        records.append(_param("traffic_base_pcu", base, 2))
    ctx = ReviewContext([], records, particulars={"lanes": lanes, "terrain": terrain})
    lane_capacity(ctx)
    return ctx


def test_service_volumes_follow_sp73_and_sp84():
    assert TWO_LANE_DSV == {"plain": 10_000, "rolling": 8_500, "hilly": 6_000}
    assert FOUR_LANE_DSV == {"plain_rolling": (40_000, 60_000), "hilly": (20_000, 30_000)}


def test_four_lane_road_past_the_six_lane_warrant():
    (obs,) = _capacity(61_000, base=23_000).observations
    assert obs.severity == "major" and obs.requirement.ref.startswith("IRC:SP:84-2019")
    assert obs.title == ("Design-year traffic of 61,000 PCU per day is above the 60,000 PCU per day "
                         "at which a four-lane road is to be widened to six lanes")
    assert "2.65 times the base-year traffic of 23,000 PCU per day" in obs.detail
    assert not _capacity(59_000).observations
    # Mountainous and steep terrain: the warrant is 30,000.
    (obs,) = _capacity(31_000, terrain="mountainous").observations
    assert "30,000 PCU per day" in obs.title


def test_two_lane_road_over_its_service_volume():
    (obs,) = _capacity(10_500, lanes=2, terrain="plain_rolling").observations
    assert obs.severity == "major"
    assert obs.title == ("Design-year traffic of 10,500 PCU per day exceeds the 10,000 PCU per day "
                         "a two-lane road carries in plain and rolling terrain")
    assert not _capacity(9_500, lanes=2).observations           # within the plain-terrain volume
    assert _capacity(6_500, lanes=2, terrain="steep").observations


def test_four_lanes_for_two_lane_traffic_is_advisory():
    (obs,) = _capacity(7_000).observations
    assert obs.severity == "advisory" and "within the 8,500 PCU per day a two-lane road" in obs.title
    assert not _capacity(9_000).observations


def test_capacity_needs_a_known_lane_count_and_projection():
    ctx = _capacity(70_000, lanes=6)
    assert not ctx.observations and "6-lane" in ctx.runs[0].skipped_reason
    ctx = ReviewContext([], [], particulars={"lanes": 4})
    lane_capacity(ctx)
    assert ctx.runs[0].examined == 0 and ctx.runs[0].skipped_reason


def test_growth_and_subgrade_floors(tmp_path):
    generate(str(tmp_path), seed=7)
    by = {}
    for o in _review(tmp_path)["observations"]:
        by.setdefault(o["check_id"], []).append(o)
    assert "growth of 4% a year is used; IRC:37 sets a minimum of 5%" in by["TR-05"][0]["title"]
    assert "Subgrade CBR of 4% is designed for" in by["TR-06"][0]["title"]
    # The design traffic is recomputed at the 5% floor, not the 4% the DPR used.
    assert "below the 54 msa" in by["TR-01"][0]["title"]


def _duration(text):
    doc = Document("main_report", "report.pdf", "", "pdf", kind="main_report")
    doc.pages.append(Page(8, text, words=[(word, i, 0, i + 1, 1) for i, word in enumerate(text.split())]))
    records, _ = extract_records([doc])
    ctx = ReviewContext([doc], records)
    count_duration(ctx)
    return ctx


def test_count_duration_reads_words_and_numbers_and_cites_the_page():
    for text in ("Traffic counts were carried out for six days.", "A 6-day count.", "Traffic count: 6 days."):
        ctx = _duration(text)
        (obs,) = ctx.observations
        assert ctx.runs[0].examined == 1 and obs.evidence[0].value == "6 days"
        assert obs.evidence[0].page == 8 and obs.evidence[0].bbox
        assert "4.1.3" in obs.requirement.ref and obs.requirement.status == "cross_checked"
    assert "1 day of" in _duration("One day traffic count.").observations[0].title


def test_count_duration_checks_each_survey_and_skips_unrelated_days():
    ctx = _duration("Seven-day 24-hour traffic volume count. Counts were conducted for 10 days.")
    assert ctx.runs[0].examined == 2 and not ctx.observations
    ctx = _duration("Traffic counts at three locations. Submit the report within 3 days.")
    assert not ctx.observations and ctx.runs[0].skipped_reason
