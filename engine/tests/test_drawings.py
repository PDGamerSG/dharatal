"""Structures from drawing volumes and tables from slide decks."""

from __future__ import annotations

import zipfile

from dharatal.extract.drawings import records_from_drawings
from dharatal.ingest import list_files, read_document
from dharatal.models import Document, Page
from dharatal.pipeline import extract_records, run_review
from dharatal.synth import generate


def _page(text: str, number: int = 1) -> Page:
    words, x = [], 20.0
    for token in text.split():
        words.append((token, x, 100.0, x + 6.0 * len(token), 110.0))
        x += 6.0 * len(token) + 4.0
    return Page(number=number, text=text, width=1191, height=842, n_words=len(words), words=words)


def _drawing(*texts: str) -> Document:
    doc = Document(id="drawings", name="Plan and Profile.pdf", path="", format="pdf", kind="drawings")
    doc.pages = [_page(t, i) for i, t in enumerate(texts, start=1)]
    return doc


def test_structure_detail_box_with_an_existing_structure():
    doc = _drawing("STRUCTURE DETAIL 14+250 12+180 P.C B.C DISMANTLE RE-CONS. 1X0.9 ØM 1X3.0 M STRUCTURE DETAIL")
    recs = records_from_drawings(doc)
    proposed = next(r for r in recs if r.scope == "proposed")
    existing = next(r for r in recs if r.scope == "existing")
    assert proposed.get("type") == "box_culvert" and proposed.get("chainage") == 12180.0
    assert proposed.get("n_spans") == 1 and proposed.get("span_m") == 3.0
    assert proposed.get("existing_chainage") == 14250.0
    assert existing.get("type") == "pipe_culvert" and existing.get("chainage") == 12180.0
    assert existing.get("existing_chainage") == 14250.0
    assert proposed.src("chainage").page == 1 and proposed.src("chainage").bbox is not None


def test_structure_detail_box_for_new_construction():
    doc = _drawing("- - - - - - 30+322 - - - - - - PUP - - - - - - NEW CONS. - - - - - - 1X7.0 M STRUCTURE DETAIL")
    recs = records_from_drawings(doc)
    assert [(r.scope, r.get("type"), r.get("chainage")) for r in recs] == [("proposed", "pup", 30322.0)]


def test_gad_title_block():
    doc = _drawing(
        "GENERAL ARRANGEMENT DRAWING OF MINOR BRIDGE AT KM 5+420 SPAN ARRANGEMENT : 3X25.0 M "
        "TOTAL LENGTH : 75.00 M OVERALL WIDTH : 12.5 M"
    )
    (rec,) = records_from_drawings(doc)
    assert rec.get("type") == "minor_bridge" and rec.get("chainage") == 5420.0
    assert rec.get("n_spans") == 3 and rec.get("span_m") == 25.0
    assert rec.get("total_length_m") == 75.0 and rec.get("width") == 12.5


def test_other_documents_are_not_read_as_drawings():
    doc = _drawing("14+250 12+180 P.C B.C DISMANTLE RE-CONS. 1X0.9 M 1X3.0 M")
    doc.kind = "main_report"
    assert records_from_drawings(doc) == []


def _pptx(path: str) -> None:
    a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    p = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'

    def cell(t: str) -> str:
        return f"<a:tc><a:txBody><a:p><a:r><a:t>{t}</a:t></a:r></a:p></a:txBody></a:tc>"

    rows = [["Sr. No.", "Design Chainage (Km)", "Span Arrangement", "Total Length (m)"],
            ["1", "5+420", "3 x 25.00", "75.00"], ["2", "9+100", "2 x 20.00", "40.00"]]
    table = "".join("<a:tr>" + "".join(cell(c) for c in r) + "</a:tr>" for r in rows)

    def shape(text: str, y: int) -> str:
        return (f'<p:sp><p:spPr><a:xfrm><a:off x="500000" y="{y}"/><a:ext cx="8000000" cy="400000"/></a:xfrm></p:spPr>'
                f"<p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>")

    slide = (
        f"<p:sld {a} {p}><p:cSld><p:spTree>"
        + shape("Proposed Structures on Project Highway", 200000)
        + shape("Minor Bridges", 900000)
        + '<p:graphicFrame><p:xfrm><a:off x="500000" y="1400000"/><a:ext cx="8000000" cy="2000000"/></p:xfrm>'
        f"<a:graphic><a:graphicData><a:tbl>{table}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>"
        "</p:spTree></p:cSld></p:sld>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", f'<p:presentation {p}><p:sldSz cx="12192000" cy="6858000"/></p:presentation>')
        zf.writestr("ppt/slides/slide1.xml", slide)


def test_slide_deck_tables_become_records(tmp_path):
    path = tmp_path / "PATSC presentation.pptx"
    _pptx(str(path))
    assert str(path) in list_files(str(tmp_path))
    doc = read_document(str(path), "d01")
    assert doc.format == "pptx" and doc.kind == "appraisal_note" and len(doc.pages) == 1
    assert doc.tables[0].caption == "Minor Bridges" and doc.tables[0].page == 1
    recs, _ = extract_records([doc])
    bridges = sorted((r.get("chainage"), r.get("type")) for r in recs if r.kind == "structure")
    assert bridges == [(5420.0, "minor_bridge"), (9100.0, "minor_bridge")]


def test_synthetic_drawings_volume_matches_the_schedules(tmp_path):
    generate(str(tmp_path), seed=7, seeded=False)
    result = run_review(str(tmp_path))
    drawings = next(d for d in result["documents"] if d["kind"] == "drawings")
    assert drawings["records"] > 50
    assert result["observations"] == []


def test_a_box_with_one_span_gives_it_to_the_existing_structure():
    doc = _drawing("19+620 17+390 P.C B.C DISMANTLE RE-CONS. 1X0.9 ØM STRUCTURE DETAIL")
    recs = records_from_drawings(doc)
    proposed = next(r for r in recs if r.scope == "proposed")
    existing = next(r for r in recs if r.scope == "existing")
    assert proposed.get("span_text") is None and proposed.get("n_spans") is None
    assert existing.get("span_text") == "1X0.9 ØM" and existing.get("pipe_dia_m") == 0.9


def test_text_of_a_drawing_is_not_read_as_prose():
    from dharatal.extract.narrative import records_from_text

    doc = _drawing("50 mm DBM 250 mm REINFORCED WMM 40 mm BC 200 mm GSB")
    doc.kind, doc.meta["reader"] = "tcs", "text only"
    assert records_from_text(doc) == []
