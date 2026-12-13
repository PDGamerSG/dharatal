import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import os

    os.environ["DHARATAL_DATA_DIR"] = str(tmp_path_factory.mktemp("data"))
    import dharatal.api.app as module

    importlib.reload(module)
    return TestClient(module.app)


def test_demo_review_decisions_and_exports(client):
    project = client.post("/api/demo").json()
    assert len(project["reviews"]) == 2
    first, second = project["reviews"]
    assert first["status"] == "done" and second["status"] == "done"

    review = client.get(f"/api/reviews/{first['id']}").json()
    observations = review["result"]["observations"]
    assert len(observations) > 30

    oid = observations[0]["id"]
    assert client.post(f"/api/reviews/{first['id']}/decisions", json={"observation_id": oid, "status": "rejected"}).status_code == 422
    ok = client.post(
        f"/api/reviews/{first['id']}/decisions",
        json={"observation_id": oid, "status": "accepted", "remark": "Confirmed on drawing", "officer": "GM (Tech)"},
    )
    assert ok.status_code == 200
    again = client.get(f"/api/reviews/{first['id']}").json()["result"]["observations"][0]
    assert again["status"] == "accepted" and again["officer"] == "GM (Tech)"

    diff = client.get(f"/api/reviews/{second['id']}/compare/{first['id']}").json()
    assert len(diff["resolved"]) >= 10 and len(diff["persisting"]) >= 15
    # The LVUP count corrected from 2 to 3 is still wrong: paired as changed, not resolved plus new.
    changed = [c for c in diff["changed"] if c["check_id"] == "XD-04"]
    assert changed and "states 2" in changed[0]["was"] and "states 3" in changed[0]["title"]
    assert not any(n["id"] == changed[0]["id"] for n in diff["new"])

    doc = next(d for d in review["result"]["documents"] if d["kind"] == "schedule_b")
    png = client.get(f"/api/reviews/{first['id']}/pages/{doc['id']}/1.png")
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
    assert client.get(f"/api/reviews/{first['id']}/pages/{doc['id']}/999.png").status_code == 404

    # Wording kept for the letter is merged into the observation and used in the letter in place of the title.
    wid = observations[1]["id"]
    kept = client.put(f"/api/reviews/{first['id']}/observations/{wid}/wording", json={"text": "  Kept wording for the letter.  "})
    assert kept.status_code == 200 and kept.json()["wording"] == "Kept wording for the letter."
    merged = next(o for o in client.get(f"/api/reviews/{first['id']}").json()["result"]["observations"] if o["id"] == wid)
    assert merged["wording"] == "Kept wording for the letter."
    import io

    from docx import Document

    letter = Document(io.BytesIO(client.get(f"/api/reviews/{first['id']}/export/letter.docx").content))
    text = "\n".join(c.text for t in letter.tables for row in t.rows for c in row.cells)
    assert "Kept wording for the letter." in text
    client.put(f"/api/reviews/{first['id']}/observations/{wid}/wording", json={"text": ""})
    cleared = next(o for o in client.get(f"/api/reviews/{first['id']}").json()["result"]["observations"] if o["id"] == wid)
    assert not cleared.get("wording")
    assert client.put(f"/api/reviews/{first['id']}/observations/nope/wording", json={"text": "x"}).status_code == 404

    placemarks = client.get(f"/api/reviews/{first['id']}/export/findings.kml")
    assert placemarks.status_code == 200 and placemarks.headers["content-type"].startswith("application/vnd.google-earth.kml+xml")
    import xml.etree.ElementTree as ET

    root = ET.fromstring(placemarks.content)
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    assert root.find(".//k:LineString", ns) is not None
    assert len(root.findall(".//k:Point", ns)) >= 20
    assert any("without a structure" in (f.findtext("k:name", namespaces=ns) or "") for f in root.findall(".//k:Folder", ns))

    # Issuing the letter numbers it, addresses it and enters the file's SHA-256 in the hash-chained log.
    import hashlib

    issued = client.get(f"/api/reviews/{first['id']}/export/letter.docx?issue=true&officer=PD%20(PIU)")
    assert issued.status_code == 200 and "letter-01.docx" in issued.headers["content-disposition"]
    sent = Document(io.BytesIO(issued.content))
    paras = "\n".join(p.text for p in sent.paragraphs)
    assert "Letter No. DPR/753B/R1/01" in paras and "Subject: Observations on the Detailed Project Report" in paras
    assert "PD (PIU)\nProject Director" in paras and "hash-chained log" in paras
    project_view = client.get(f"/api/projects/{project['id']}").json()
    entry = next(e for e in project_view["decision_log"] if e["status"] == "issued")
    assert hashlib.sha256(issued.content).hexdigest() in entry["remark"] and entry["observation_id"] == "letter R1"
    assert project_view["log_check"]["ok"]
    again = client.get(f"/api/reviews/{first['id']}/export/letter.docx?issue=true")
    assert "letter-02.docx" in again.headers["content-disposition"]

    for kind in ("register.xlsx", "letter.docx", "result.json"):
        r = client.get(f"/api/reviews/{first['id']}/export/{kind}")
        assert r.status_code == 200 and len(r.content) > 2000

    assert client.get("/api/rules").json()["rules"]["pack"] == "irc-nh-core"


def test_board_holds_the_latest_review_of_each_project(client):
    board = client.get("/api/board").json()
    demo = next(p for p in board["projects"] if p["name"].startswith("Demo"))
    assert demo["revision"] == 2 and demo["consultant"] == "Demo Consultants (synthetic)"
    review = client.get(f"/api/reviews/{demo['review_id']}").json()["result"]["observations"]
    cards = [c for c in board["cards"] if c["project_id"] == demo["id"]]
    assert len(cards) == len(review) > 0
    status = {o["id"]: o["status"] for o in review}
    assert all(c["status"] == status[c["id"]] and c["review_id"] == demo["review_id"] for c in cards)
    assert any(c["cost_high"] for c in cards if c["category"] == "ground")

    card = next(c for c in cards if c["status"] == "pending_review")
    client.post(f"/api/reviews/{card['review_id']}/decisions",
                json={"observation_ids": [card["id"]], "status": "referred", "officer": "SE (Bridges)"})
    moved = next(c for c in client.get("/api/board").json()["cards"] if c["id"] == card["id"] and c["project_id"] == demo["id"])
    assert moved["status"] == "referred" and moved["officer"] == "SE (Bridges)"


def test_upload_rejects_unsupported_files(client):
    pid = client.post("/api/projects", json={"name": "Upload test"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/reviews", files=[("files", ("notes.txt", b"hello", "text/plain"))])
    assert r.status_code == 422



def test_demo_is_reused_on_the_open_site(client, monkeypatch):
    """With DHARATAL_DEMO_REUSE=1 a second press returns the finished demo instead of a copy."""
    monkeypatch.setenv("DHARATAL_DEMO_REUSE", "1")
    first = client.post("/api/demo").json()
    before = len(client.get("/api/projects").json())
    again = client.post("/api/demo").json()
    assert again["id"] == first["id"]
    assert len(client.get("/api/projects").json()) == before
