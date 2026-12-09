import importlib
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient

from dharatal.export.note import paragraphs


def _result(statuses):
    obs = [
        {"id": f"o{i}", "check_id": "STR-01", "severity": sev, "title": f"Finding {i}", "chainage": 1000.0 * i, "status": st}
        for i, (sev, st) in enumerate(statuses)
    ]
    return {
        "generated_at": "2026-12-10T00:00:00Z",
        "project": {"nh_number": "753B"},
        "coverage": {"files": 8, "pdf_pages": 40, "pdf_pages_read": 40, "sheets": 6, "checks_run": 49, "items_examined": 1400},
        "observations": obs,
    }


def test_recommendation_follows_the_rule():
    project = {"name": "P", "particulars": {"consultant": "Acme"}}
    review = {"revision": 2, "label": "R2"}
    returned = paragraphs(_result([("critical", "accepted"), ("minor", "pending_review"), ("major", "rejected")]), review, project)
    text = "\n".join(t for _, t in returned)
    assert "returned to the consultant for compliance with 1 critical observation," in text
    assert "accepted 1, rejected 1 and referred 0; 1 await a decision" in text
    assert "DPR consultant: Acme." in text

    clear = paragraphs(_result([("critical", "rejected"), ("minor", "accepted")]), review, project)
    assert any("may be considered for approval" in t for _, t in clear)


def test_note_export_in_two_languages(configured, tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    r1, r2 = (r["id"] for r in client.post("/api/demo").json()["reviews"])
    note = client.get(f"/api/reviews/{r2}/export/note.docx")
    assert note.status_code == 200 and "note-for-approval" in note.headers["content-disposition"]
    text = "\n".join(p.text for p in Document(BytesIO(note.content)).paragraphs)
    assert "Compliance since R1" in text and "returned to the consultant" in text

    hindi = client.get(f"/api/reviews/{r2}/export/note.docx?lang=hi-IN")
    text = "\n".join(p.text for p in Document(BytesIO(hindi.content)).paragraphs)
    assert "हिन्दी:" in text and "The English text governs" in text
