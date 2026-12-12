"""Invented land schedules, including cases outside the demo layout."""

import pytest

from dharatal.checks.base import ReviewContext
from dharatal.checks.land import land_checks
from dharatal.frames import resolve_frames
from dharatal.models import Document, Page, Table
from dharatal.pipeline import extract_records

CHAINAGE = ["Design Chainage From (km)", "Design Chainage To (km)"]
ROW = CHAINAGE + ["Existing ROW (m)", "Proposed ROW width (m)"]
TCS = CHAINAGE + ["TCS Type", "Total width (m)"]


def _document(kind, *tables):
    doc = Document(kind, f"{kind}.pdf", "", "pdf", kind=kind)
    for i, (header, rows, caption) in enumerate(tables):
        doc.tables.append(Table(kind, i, header, rows, page=i + 1, caption=caption))
    return doc


def _review(*docs, lanes=4, limits=(0, 1000)):
    records, _ = extract_records(list(docs))
    parts = {"lanes": lanes, "start_chainage_m": limits[0], "end_chainage_m": limits[1]}
    ctx = ReviewContext(list(docs), records, particulars=parts, chainages=resolve_frames(records))
    land_checks(ctx)
    return ctx


def _findings(ctx, check):
    return [o for o in ctx.observations if o.check_id == check]


def test_extraction_and_clean_combined_statement():
    doc = _document("schedule_a", (
        ["Existing Chainage From", "Existing Chainage To", *CHAINAGE, "Existing Right-of-Way (m)",
         "Additional land width (m)", "Area to be acquired (ha)", "Name of Village", "District"],
        [["2+000", "3+000", "0+000", "1+000", "20", "40 m", "4.0000", "East", "North"],
         ["Total", "", "", "", "", "", "4", "", ""]], "Land acquisition",
    ))
    ctx = _review(doc, _document("schedule_b", (TCS, [["0", "1", "TCS-1", "60"]], "Cross-sections")))
    row, total = ctx.of_kind("row", totals=True)
    assert row.get("frame") == "design" and row.get("existing_ch_from") == 2000
    assert row.get("existing_row_m") == 20 and row.get("additional_width_m") == 40
    assert row.get("village") == "East" and row.get("district") == "North"
    assert row.get("land_area_ha") == 4 and total.is_total
    assert row.src("land_area_ha").row == 1 and total.src("land_area_ha").row == 2
    assert not ctx.observations
    assert [r.examined for r in ctx.runs] == [1, 1, 2, 1]
    assert not any(r.skipped_reason for r in ctx.runs)


def test_formation_uses_only_positive_overlap_and_converted_chainage():
    site = _document("schedule_a", (["From", "To", "EROW", "PROW"],
                                    [["12", "13", "20", "40"]], "Right of way"))
    design = _document("schedule_b",
                       (["Existing Chainage From", "Existing Chainage To", *CHAINAGE],
                        [["12", "13", "10", "11"]], "Realignment"),
                       (TCS, [["9", "10", "TCS-1", "50"], ["10", "10.5", "TCS-2", "40"],
                              ["10.5", "11", "TCS-3", "45"]], "Typical cross sections"))
    ctx = _review(site, design, limits=(10000, 11000))
    assert ctx.runs[0].examined == 2
    finding, = _findings(ctx, "LA-01")
    assert finding.chainage == 10500 and finding.severity == "major"
    assert [(e.doc_id, e.page, e.row) for e in finding.evidence] == [("schedule_a", 1, 1), ("schedule_b", 2, 3)]
    assert not _findings(ctx, "LA-02")


def test_type_width_in_prose_or_separate_table_must_be_unambiguous():
    site = _document("schedule_a", (ROW, [["0", "1", "20", "40"]], "ROW"))
    design = _document("schedule_b", (CHAINAGE + ["TCS type"], [["0", "1", "TCS-2"]], "Proposed TCS"))
    words = [(word, i, 1, i + 1, 2) for i, word in enumerate("TCS 2: Total width 45 m".split())]
    design.pages.append(Page(3, "", words=words))
    finding, = _findings(_review(site, design), "LA-01")
    assert finding.evidence[-1].page == 3 and finding.evidence[-1].bbox
    sizes = _document("tcs", (["TCS Type", "Formation width (m)"], [["TCS-2", "48"]], "Widths"))
    assert not _findings(_review(site, design, sizes), "LA-01")
    design.pages.clear()
    finding, = _findings(_review(site, design, sizes), "LA-01")
    assert finding.evidence[-1].doc_id == "tcs"


def test_coverage_clips_to_limits_and_keeps_farthest_end_for_nested_rows():
    rows = [["0.7", "0.8", "20", "60"], ["0.02", "0.6", "20", "60"], ["0.2", "0.23", "20", "60"]]
    site = _document("schedule_a", (ROW, rows, "ROW"),
                     (CHAINAGE + ["Additional width", "Land area (ha)"], [["0", "1", "40", "4"]], "Land"))
    ctx = _review(site)
    findings = _findings(ctx, "LA-02")
    assert [(o.chainage, o.severity) for o in findings] == [(0, "minor"), (200, "minor"), (600, "major"), (800, "major")]
    assert "30 m overlap" in findings[1].title
    assert [e.row for e in findings[2].evidence] == [2, 1]
    assert all(e.page == 1 and e.row for o in findings for e in o.evidence)
    rows[:] = [["0", "0.5", "20", "60"], ["0.501", "1.1", "20", "60"]]
    assert not _review(site).observations


@pytest.mark.parametrize("area,total,errors", [
    ("3.6", "3.96", []), ("4.4", "3.96", []), ("4.401", "4.401", ["stretch"]),
    ("4", "4.401", ["total"]), ("3.5", "4", ["stretch", "total"]),
])
def test_area_and_total_use_ten_percent_of_calculated_value(area, total, errors):
    rows = [["0", "1", "20", "60", area], ["Grand Total", "", "", "", total]]
    ctx = _review(_document("land_plan", (ROW + ["Land acquisition (hectares)"], rows, "Land")))
    findings = _findings(ctx, "LA-03")
    assert ctx.runs[2].examined == 2
    assert ["total" if o.chainage is None else "stretch" for o in findings] == errors
    for o in findings:
        assert o.severity == "major"
        assert [e.row for e in o.evidence] == ([2, 1] if o.chainage is None else [1])


def test_separate_area_statement_needs_matching_widths_and_complete_sum():
    site = _document("schedule_a", (ROW, [["0", "1", "60", "60"]], "ROW"))
    areas = _document("land_plan", (CHAINAGE + ["Land area (ha)"],
                                   [["0", "1", "1"], ["1", "2", ""], ["Total", "", "3"]], "Land"))
    finding, = _findings(_review(site, areas), "LA-03")
    assert [e.doc_id for e in finding.evidence] == ["land_plan", "schedule_a"]
    assert "against 0 ha" in finding.title


def test_advisory_only_for_four_lanes_and_only_outside_row_deviations():
    site = _document("schedule_a", (ROW, [["0", "0.5", "20", "45"], ["0.5", "1", "20", "45"]], "ROW"))
    exceptions = _document("schedule_d", (CHAINAGE + ["Description"],
                           [["0", "0.5", "Right of Way"], ["0.5", "1", "Curve radius"]], "Deviations"))
    ctx = _review(site, exceptions)
    finding, = ctx.observations
    assert finding.check_id == "LA-04" and finding.chainage == 500
    assert finding.severity == "advisory" and finding.evidence[0].row == 2
    assert "2.3" in finding.requirement.ref and "60 m" in finding.requirement.text
    assert finding.requirement.status == "cross_checked"
    for lanes in (2, 6, None):
        other = _review(site, lanes=lanes)
        assert not other.observations and other.runs[-1].skipped_reason
    project = _document("schedule_d", (["Item", "Modified provision"], [["ROW", "45 m"]], "Deviations"))
    assert not _review(site, project).observations


def test_absent_or_ambiguous_width_does_not_create_findings():
    tcs = _document("schedule_b", (TCS, [["0", "1", "TCS-1", "45"]], "Typical cross-sections"))
    absent = _review(tcs)
    assert not absent.observations and len(absent.runs) == 4
    assert all(r.examined == 0 and "ROW" in r.skipped_reason for r in absent.runs)
    site = _document("schedule_a", (ROW, [["0", "1", "20", "30-60"]], "ROW"))
    assert not _review(site, tcs).observations


def test_inline_width_and_local_row_deviation_do_not_hide_a_physical_mismatch():
    site = _document("schedule_a", (ROW, [["0", "1", "20", "40"]], "ROW"))
    design = _document("schedule_b", (CHAINAGE + ["TCS Type"], [["0", "1", "TCS-2 (Total width 45 m)"]], "TCS"))
    deviation = _document("schedule_d", (CHAINAGE + ["Proposed ROW"], [["0", "1", "40"]], "ROW deviations"))
    ctx = _review(site, design, deviation)
    finding, = ctx.observations
    assert finding.check_id == "LA-01" and len(finding.evidence) == 2
    assert ctx.of_kind("segment")[0].get("tcs_type") == "TCS-2"


def test_area_in_square_metres_is_not_a_width_or_hectares():
    site = _document("schedule_a", (CHAINAGE + ["Existing ROW", "Additional land (sq m)"],
                                    [["0", "1", "20", "40000"]], "Land"))
    ctx = _review(site)
    assert ctx.of_kind("row")[0].get("additional_width_m") is None
    assert not ctx.observations and ctx.runs[2].skipped_reason
