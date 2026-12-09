"""Layouts that submitted DPRs use and the synthetic package does not.

Every fixture here is invented. Each one reproduces a way of laying out a
table, a workbook or an alignment file that the readers must cope with.
"""

from openpyxl import Workbook

from dharatal.checks import arithmetic, code, workbook
from dharatal.checks.base import ReviewContext
from dharatal.extract.tables import parse_span, records_from_table, table_kind, table_layout
from dharatal.frames import resolve_frames
from dharatal.geo.alignment import Alignment, calibrate
from dharatal.geo.ground import overpass_query, query_box
from dharatal.ingest import read_document
from dharatal.ingest.grid import Cell, join_heading, normalise
from dharatal.models import Document, Record, Source, Table
from dharatal.pipeline import extract_records


def _cells(rows):
    """Cells of a plain grid; a (text, column span) pair makes a merged heading."""
    out, n_cols = [], 0
    for r, row in enumerate(rows):
        c = 0
        for item in row:
            text, span = item if isinstance(item, tuple) else (item, 1)
            out.append(Cell(text, r, c, r, c + span - 1))
            c += span
        n_cols = max(n_cols, c)
    return out, len(rows), n_cols


def test_heading_over_two_rows_is_joined_to_its_columns():
    cells, n_rows, n_cols = _cells(
        [
            ["Sr. No.", ("Design Chainage (km)", 2), "Length (m)"],
            ["", "From", "To", ""],
            ["(1)", "(2)", "(3)", "(4)"],
            ["1", "10+000", "10+400", "400"],
            ["2", "10+400", "11+150", "750"],
        ]
    )
    grid = normalise(cells, n_rows, n_cols)
    assert grid.header == ["Sr. No.", "Design Chainage (km) From", "Design Chainage (km) To", "Length (m)"]
    assert grid.body == [["1", "10+000", "10+400", "400"], ["2", "10+400", "11+150", "750"]]


def test_heading_text_is_mended():
    assert join_heading(["Design Chaina", "ge (km)"]) == "Design Chainage (km)"
    # a heading drawn across three columns is read three times
    assert join_heading(["Proposed Span Proposed Span Proposed Span", "(m)"]) == "Proposed Span (m)"


def _table(header, rows, **kw):
    return Table(doc_id="d1", index=kw.pop("index", 0), header=header, rows=rows, page=1, **kw)


def _doc(kind, tables):
    doc = Document(id="d1", name=f"{kind}.pdf", path="", format="pdf")
    doc.kind = kind
    doc.tables = tables
    return doc


def test_existing_and_design_chainage_in_one_table():
    table = _table(
        ["Sr. No.", "Existing Chainage (km) From", "Existing Chainage (km) To", "Design Chainage (km) From", "Design Chainage (km) To", "Length (km)"],
        [["1", "13+560", "19+960", "11+300", "17+700", "6.400"]],
        caption="Realignments",
    )
    layout = table_layout(table)
    assert layout.roles[1:5] == ["existing_ch_from", "existing_ch_to", "ch_from", "ch_to"]
    assert layout.frame == "design"
    kind, records = records_from_table(_doc("schedule_b", [table]), table)
    assert kind == "segment"
    assert records[0].get("ch_from") == 11300 and records[0].get("existing_ch_from") == 13560


def test_table_in_existing_chainage_only():
    table = _table(["Sr. No.", "Existing Chainage (km)", "Type of Structure", "Span Arrangement (m)"], [["1", "8+250", "Minor Bridge", "2 x 8.0"]])
    assert table_layout(table).frame == "existing"
    _, records = records_from_table(_doc("main_report", [table]), table)
    assert records[0].get("frame") == "existing" and records[0].scope == "existing"


def test_table_without_headings_that_states_counts():
    table = _table(["", "", ""], [["(a)", "No. of Major Bridges", "03"], ["(b)", "No. of Minor Bridges", "07"], ["(c)", "No. of ROB", "Nil"]])
    assert table_kind(table, table_layout(table).roles) == "count"
    _, records = records_from_table(_doc("schedule_a", [table]), table)
    assert [(r.get("type"), r.get("count")) for r in records] == [("major_bridge", 3.0), ("minor_bridge", 7.0), ("rob", 0.0)]


def test_spans_of_several_lengths():
    span = parse_span("4x30 + 4x35 + 4x30")
    assert (span["n_spans"], span["span_m"], span["span_total_m"]) == (12, 35.0, 380.0)


def _segment(doc_kind, doc_id, row, a, b, group, frame=None, **attrs):
    rec = Record(
        id=f"{doc_id}:r{row}", kind="segment", doc_id=doc_id, doc_name=doc_id, doc_kind=doc_kind, table=0, ltable=0, row=row,
        group=group, attrs={"ch_from": a, "ch_to": b, **attrs},
        sources={"_row": Source(doc_id=doc_id, doc_name=doc_id, snippet="row")},
    )
    if frame:
        rec.attrs["frame"] = frame
    return rec


def test_conversion_between_existing_and_design_chainage():
    records = [_segment("schedule_b", "b", i, 10000 + i * 2000, 12000 + i * 2000, "tcs", "design") for i in range(5)]
    records += [_segment("schedule_a", "a", i, 12000 + i * 2100, 14100 + i * 2100, "lane_configuration") for i in range(5)]
    # one realignment row prints both chainages
    records.append(_segment("schedule_b", "b", 9, 15000, 16000, "bypass", "design", existing_ch_from=17200, existing_ch_to=18250))
    chainages = resolve_frames(records)
    assert not chainages.identical
    assert chainages.extents == {"existing": (12000, 22500), "design": (10000, 20000)}
    assert chainages.to_design(12000) == 10000 and chainages.to_existing(20000) == 22500
    assert chainages.to_design(17200) == 15000
    assert records[5].get("frame") == "existing"          # Schedule A describes the existing road
    assert 15000 < chainages.to_design(17700) < 16000


def test_no_conversion_when_the_dpr_has_one_chainage():
    records = [_segment("schedule_b", "b", i, i * 1000, (i + 1) * 1000, "tcs") for i in range(4)]
    chainages = resolve_frames(records)
    assert chainages.identical and chainages.to_design(2500) == 2500


def test_alignment_is_placed_by_its_own_chainage_labels():
    # the line is drawn from the end of the project back to the start
    points = [(77.0, 20.0 + i * 0.0009) for i in range(60, -1, -1)]
    line = Alignment(points=points, start_chainage=0.0)
    labels = []
    for k in range(0, 13):
        lon, lat = Alignment(points=list(reversed(points))).point_at(k * 500.0)
        labels.append((40000.0 + k * 500.0, lon, lat))
    fit = calibrate(line, labels)
    assert fit["reverse"] is True
    assert abs(fit["start_chainage"] - 40000.0) < 2.0
    assert calibrate(line, labels[:3]) is None   # too few labels to trust


def test_map_request_holds_a_coarse_box_and_not_the_alignment():
    line = Alignment(points=[(77.4567, 20.5678), (77.4911, 20.6033)])
    assert query_box(line) == (20.5, 77.4, 20.65, 77.55)
    query = overpass_query(line)
    assert "77.4567" not in query and "around" not in query
    assert "around" in overpass_query(line, mode="corridor")


def _estimate(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Abstract"
    ws.append(["Sr. No.", "Description of Item", "Amount (Rs.)"])
    for i, (name, amount) in enumerate([("Earthwork", 1200000), ("Granular sub-base", 2500000), ("Bituminous work", 4100000), ("Road furniture", 350000), ("Drainage", 800000)], start=1):
        ws.append([i, name, amount])
    ws.append(["", "Civil cost", "=SUM(C2:C4)"])                # row 7: stops two rows short
    ws.append(["", "Contingencies @ 3% of civil cost", "=C7*5%"])  # row 8: label and formula disagree
    ws.append(["", "GST @ 18%", "=C7*1.18-C7"])                    # row 9: agrees with its label
    ws.append(["", "Utility shifting", "=Utilities!B2"])           # row 10: read from a hidden sheet
    ws.append(["", "Total", 9500000])                              # row 11: typed in
    hidden = wb.create_sheet("Utilities")
    hidden.append(["Item", "Amount"])
    hidden.append(["Electric lines", 420000])
    hidden.sheet_state = "hidden"
    wb.save(path)


def _review_workbook(tmp_path):
    path = tmp_path / "Cost Estimate.xlsx"
    _estimate(path)
    doc = read_document(str(path), "d1")
    records, _ = extract_records([doc])
    ctx = ReviewContext(docs=[doc], records=records)
    for check in workbook.ALL:
        check(ctx)
    return doc, ctx


def test_workbook_formulas_are_audited(tmp_path):
    doc, ctx = _review_workbook(tmp_path)
    assert doc.hidden_sheets == ["Utilities"]
    found = {o.check_id: o for o in ctx.observations}
    assert "stops at row 4" in found["WB-02"].title and "2 value(s)" in found["WB-02"].title
    assert "3%" in found["WB-03"].title and "5%" in found["WB-03"].title
    assert len([o for o in ctx.observations if o.check_id == "WB-03"]) == 1    # the GST row is consistent
    assert "1 of 2 sheets" in found["WB-04"].title and found["WB-04"].severity == "minor"
    assert "1 total(s)" in found["WB-01"].title


def test_hidden_sheet_is_not_reviewed(tmp_path):
    doc, ctx = _review_workbook(tmp_path)
    assert all(t.sheet != "Utilities" for t in doc.tables)
    assert "Utilities" in doc.values and "Utilities" not in doc.labels


def _structure(row, chainage, kind="box_culvert", frame="design"):
    return Record(
        id=f"s{row}", kind="structure", doc_id="b", doc_name="Schedule B", doc_kind="schedule_b", table=0, ltable=0, row=row,
        scope="proposed", attrs={"chainage": chainage, "type": kind, "frame": frame},
        sources={"_row": Source(doc_id="b", doc_name="Schedule B", snippet=str(chainage)), "chainage": Source(doc_id="b", doc_name="Schedule B", snippet=str(chainage))},
    )


def _sequence_flags(chainages):
    ctx = ReviewContext(docs=[], records=[_structure(i, ch) for i, ch in enumerate(chainages, start=1)])
    arithmetic.chainage_range(ctx)
    return [o.chainage for o in ctx.observations]


def test_one_row_out_of_place_is_a_mistyped_chainage():
    assert _sequence_flags([1000, 2000, 1200, 3000, 4000, 5000]) == [1200]     # too low
    assert _sequence_flags([1000, 2000, 9000, 3000, 4000, 5000]) == [9000]     # too high


def test_list_that_starts_again_is_not_out_of_sequence():
    assert _sequence_flags([1000, 2000, 3000, 4000, 1100, 2100, 3100, 4100, 5000, 6000, 7000]) == []


def test_curve_inside_a_declared_deviation_is_not_reported():
    deviation = _segment("schedule_d", "d", 1, 5000, 6000, "deviation_in_design_speed", "design")
    deviation.sources["_row"].caption = "Sections with a deviation in design speed"

    def curve(row, chainage):
        return Record(
            id=f"c{row}", kind="curve", doc_id="c", doc_name="Curve report", doc_kind="curve_report", table=0, ltable=0, row=row,
            attrs={"chainage": chainage, "radius": 300.0, "frame": "design"},
            sources={"_row": Source(doc_id="c", doc_name="Curve report", snippet="300"), "radius": Source(doc_id="c", doc_name="Curve report", snippet="300")},
        )

    ctx = ReviewContext(docs=[], records=[deviation, curve(1, 5500), curve(2, 8000)], particulars={"terrain": "plain_rolling"})
    code.code_compliance(ctx)
    flagged = [o.chainage for o in ctx.observations if o.check_id == "GEO-02"]
    assert flagged == [8000]
