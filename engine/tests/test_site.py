import importlib
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient


def test_site_sheet_lists_ground_findings_in_two_languages(configured, tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    r1 = client.post("/api/demo").json()["reviews"][0]["id"]
    ground = [o for o in client.get(f"/api/reviews/{r1}").json()["result"]["observations"] if o["category"] == "ground"
              and any(e["kind"] == "ground" and e["lat"] for e in o["evidence"])]
    sheet = client.get(f"/api/reviews/{r1}/export/site-visit.docx")
    assert sheet.status_code == 200 and "site-verification" in sheet.headers["content-disposition"]
    table = Document(BytesIO(sheet.content)).tables[0]
    assert len(table.rows) == 1 + len(ground) and len(ground) >= 3
    assert "openstreetmap.org" in table.rows[1].cells[1].text and "Ch. " in table.rows[1].cells[1].text

    hindi = Document(BytesIO(client.get(f"/api/reviews/{r1}/export/site-visit.docx?lang=hi-IN").content))
    assert "हिन्दी:" in hindi.tables[0].rows[1].cells[4].text
