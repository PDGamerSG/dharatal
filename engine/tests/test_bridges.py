"""Six-lane provision for new bridges, IRC:SP:84-2019 clause 7.3(ii)(c)."""

import pytest

from dharatal.checks.base import ReviewContext
from dharatal.checks.bridges import bridge_width
from dharatal.models import Document, Page, Table
from dharatal.pipeline import extract_records, run_review
from dharatal.synth import generate


def _check(traffic=30_001, *, rows=None, text=""):
    main = Document("main_report", "report.pdf", "", "pdf", kind="main_report")
    if traffic is not None:
        line = f"Base-year traffic is {traffic:,} PCU per day."
        main.pages.append(Page(7, line, words=[(word, i, 0, i + 1, 1) for i, word in enumerate(line.split())]))
    schedule = Document("schedule_b", "schedule.pdf", "", "pdf", kind="schedule_b")
    schedule.pages.append(Page(3, text))
    if rows is None:
        rows = [["12+350", "Major Bridge", "4", "New"]]
    if rows:
        schedule.tables.append(Table(schedule.id, 0, ["Design Chainage (km)", "Type of Structure", "Lanes", "Remarks"],
                                     rows, page=4))
    docs = [main, schedule]
    records, _ = extract_records(docs)
    ctx = ReviewContext(docs, records)
    bridge_width(ctx)
    return ctx


def test_bridge_threshold_is_strict_and_cites_traffic_and_schedule():
    ctx = _check(30_000)
    assert ctx.runs[0].examined == 1 and not ctx.observations
    (obs,) = _check().observations
    assert obs.severity == "major" and "30,001" in obs.title
    assert "7.3(ii)(c)" in obs.requirement.ref and obs.requirement.status == "cross_checked"
    assert [(e.doc_kind, e.page, e.row) for e in obs.evidence] == [("main_report", 7, None), ("schedule_b", 4, 1)]


@pytest.mark.parametrize("text", [
    "New bridges shall conform to 6-lane standards with footpaths.",
    "A six lane major bridge shall be built.",
    "New bridges shall carry six lanes.",
    "The width of new bridges shall be as per six-lane standards.",
])
def test_schedule_b_can_identify_the_width(text):
    ctx = _check(text=text)
    assert not ctx.observations and not ctx.runs[0].skipped_reason


def test_one_new_bridge_row_with_six_lanes_suffices():
    for lanes, remarks in [("6", "New"), ("", "New six-lane width")]:
        ctx = _check(rows=[["12+350", "Major Bridge", "4", "New"], ["13+200", "Minor Bridge", lanes, remarks]])
        assert ctx.runs[0].examined == 3 and not ctx.observations


def test_unrelated_six_lane_mentions_do_not_satisfy_the_check():
    ctx = _check(rows=[["10+000", "Major Bridge", "6", "Existing"], ["11+000", "Box Culvert", "6", "New"],
                       ["12+350", "Minor Bridge", "4", "New"]],
                 text=("The highway has six lanes. Existing six-lane bridges will be retained. "
                       "New bridges on the six-lane project highway will have four lanes."))
    (obs,) = ctx.observations
    assert obs.evidence[1].row == 3


def test_bridge_check_needs_base_traffic_and_a_new_bridge():
    for ctx in (_check(None), _check(rows=[], text="No new bridges are proposed."),
                _check(rows=[["12+350", "Minor Bridge", "4", "Existing"]])):
        assert not ctx.observations and ctx.runs[0].skipped_reason
    (obs,) = _check(rows=[], text="New bridges shall have four lanes.").observations
    assert obs.evidence[1].page == 3 and "four lanes" in obs.evidence[1].snippet


def test_s61_alone_raises_only_the_bridge_check(tmp_path):
    errors = generate(str(tmp_path))["errors"]
    generate(str(tmp_path), skip={e["id"] for e in errors if e["id"] != "S61"})
    (obs,) = run_review(str(tmp_path))["observations"]
    assert obs["check_id"] == "STR-08" and obs["evidence"][0]["value"] == "32,000 PCU per day"
    assert obs["evidence"][1]["doc_kind"] == "schedule_b"
