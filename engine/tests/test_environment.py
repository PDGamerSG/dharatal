"""EN-01: prior environmental clearance under item 7(f) of the EIA Notification, on invented schedules.

The synthetic DPR is a 57 km project, below the 100 km trigger, so these
cases are built by hand instead of being seeded into it.
"""

from dharatal.checks.base import ReviewContext
from dharatal.checks.environment import environmental_clearance
from dharatal.frames import resolve_frames
from dharatal.models import Document, Page, Record, Source, Table
from dharatal.pipeline import extract_records

LAND = ["Design Chainage From (km)", "Design Chainage To (km)", "Existing ROW (m)", "Additional land width (m)"]
NO_EC = "Chapter 9 Environmental Impact Assessment and Social Assessment. Environmental screening was carried out."


def _param(name, value, n):
    src = Source("main_report", "main_report.pdf", "main_report", page=2, snippet=f"{value} km")
    return Record(f"p{n}", "param", "main_report", "main_report.pdf", "main_report",
                  attrs={"name": name, "value": float(value)}, sources={"_row": src, "value": src})


def _review(length_km, rows, text=NO_EC, caption="Table 4.2: Land acquisition statement", corridor_km=None):
    report = Document("main_report", "main_report.pdf", "", "pdf", kind="main_report",
                      pages=[Page(1, text, n_words=len(text.split()))])
    site = Document("schedule_a", "schedule_a.pdf", "", "pdf", kind="schedule_a")
    if rows:
        site.tables.append(Table("schedule_a", 0, LAND, rows, page=3, caption=caption))
    records, _ = extract_records([report, site])
    records.append(_param("project_length_km", length_km, 1))
    if corridor_km:
        records.append(_param("corridor_length_km", corridor_km, 2))
    ctx = ReviewContext([report, site], records, particulars={"lanes": 4}, chainages=resolve_frames(records))
    environmental_clearance(ctx)
    return ctx


WIDE = [["0+000", "40+000", "20", "30"], ["40+000", "60+000", "15", "45"], ["60+000", "120+000", "20", "35"]]


def test_long_expansion_with_wide_land_and_no_clearance_is_major():
    ctx = _review(120, WIDE)
    (obs,) = ctx.observations
    assert obs.check_id == "EN-01" and obs.severity == "major" and obs.chainage == 40000
    assert obs.title == ("No prior environmental clearance is discussed for a 120 km highway expansion "
                         "that adds 45 m of right of way from 40+000 to 60+000")
    assert "1 of 3 stretches" in obs.detail
    assert obs.requirement.ref.startswith("EIA Notification, 2006") and "S.O. 2559(E)" in obs.requirement.ref
    assert any(e.label == "DPR text searched" for e in obs.evidence)


def test_clearance_discussed_in_the_dpr_passes():
    for text in ("Prior environmental clearance will be obtained from MoEF&CC.", "The EC application is under process.",
                 "Form-1 is uploaded on PARIVESH."):
        assert not _review(120, WIDE, text=text).observations


def test_realignment_allows_sixty_metres():
    assert not _review(120, WIDE, caption="Land acquisition for the bypass").observations
    rows = [["0+000", "120+000", "0", "62"]]
    assert _review(120, rows, caption="Land acquisition for the bypass").observations


def test_widths_within_forty_metres_pass():
    ctx = _review(120, [["0+000", "120+000", "20", "40"]])
    assert not ctx.observations and ctx.runs[0].examined == 2


def test_project_under_100_km_examines_the_length_only():
    ctx = _review(57, WIDE)
    assert not ctx.observations and ctx.runs[0].examined == 1 and not ctx.runs[0].skipped_reason


def test_a_package_of_a_longer_corridor_is_covered():
    (obs,) = _review(80, WIDE, corridor_km=140).observations
    assert "a package of a 140 km corridor" in obs.title
    assert [e.label for e in obs.evidence][:2] == ["Length of the whole corridor", "Project length"]


def test_long_project_without_land_widths_is_advisory():
    (obs,) = _review(120, []).observations
    assert obs.severity == "advisory" and obs.title.startswith("No land widths to decide whether")


def test_no_length_skips():
    report = Document("main_report", "main_report.pdf", "", "pdf", kind="main_report")
    ctx = ReviewContext([report], [])
    environmental_clearance(ctx)
    assert ctx.runs[0].examined == 0 and ctx.runs[0].skipped_reason == "Project length not stated."
