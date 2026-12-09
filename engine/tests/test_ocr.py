import io
import os

import pytest

from dharatal import ocr
from dharatal.models import Document, Page
from dharatal.pipeline import run_review
from dharatal.synth import generate


def test_markdown_tables_and_text():
    from tests.sarvam_stub import OCR_MARKDOWN

    tables = ocr.markdown_tables(OCR_MARKDOWN)
    assert len(tables) == 1
    caption, rows = tables[0]
    assert caption == "Table 7.1: Minor bridges (scanned)" and len(rows) == 3
    assert "80 km/h" in ocr.plain_text(OCR_MARKDOWN) and "|" not in ocr.plain_text(OCR_MARKDOWN)

    doc = Document(id="d1", name="scan.pdf", path="", format="pdf", pages=[Page(number=1, text="")])
    assert ocr.apply(doc, 1, OCR_MARKDOWN) == 1
    assert doc.pages[0].machine_readable and doc.meta["ocr_pages"] == [1]
    assert doc.tables[0].page == 1 and len(doc.tables[0].rows) == 2


def _scanned_pdf(path):
    """A page with a picture and no text layer, like a scan."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    from PIL import Image

    img = Image.new("RGB", (400, 300), "white")
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawImage(ImageReader(img), 50, 400, width=400, height=300)
    c.showPage()
    c.save()


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("DHARATAL_OCR", raising=False)
    assert not ocr.configured()


def test_scanned_page_is_read_and_its_table_used(configured, monkeypatch, tmp_path):
    monkeypatch.setenv("DHARATAL_OCR", "sarvam")
    generate(str(tmp_path), seeded=False)
    _scanned_pdf(tmp_path / "Annexure 7 scanned.pdf")
    result = run_review(str(tmp_path))
    scan = next(d for d in result["documents"] if d["name"] == "Annexure 7 scanned.pdf")
    assert scan["meta"]["ocr_pages"] == [1] and scan["unread_pages"] == []
    assert result["coverage"]["pdf_pages_ocr"] == 1 and result["coverage"]["ocr"]["tables"] == 1
    assert scan["records"] >= 2
    assert "ocr" in configured.calls
    # The scanned list names a bridge at 9+990 that no other list has: the cross-document checks use it.
    assert any(o["check_id"] == "XD-02" and "9+990" in o["title"] and "Annexure 7 scanned.pdf" in o["title"] for o in result["observations"])
