import importlib
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from dharatal import replies


def test_positions_are_read_in_common_wordings():
    assert replies.position("Complied") == "complied"
    assert replies.position("  partially complied ") == "partly_complied"
    assert replies.position("Not agreed - see note") == "not_agreed"
    assert replies.position("Noted") == "clarified"
    assert replies.position("") is None


def test_replies_round_trip_and_claims_checked(tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    r1, r2 = (r["id"] for r in client.post("/api/demo").json()["reviews"])
    diff = client.get(f"/api/reviews/{r2}/compare/{r1}").json()
    fixed = [o["id"] for o in diff["resolved"]]
    open_ = [o["id"] for o in diff["persisting"]]

    register = client.get(f"/api/reviews/{r1}/export/register.xlsx").content
    wb = load_workbook(BytesIO(register))
    ws = wb["Observations"]
    head = [c.value for c in ws[1]]
    col_id, col_reply, col_pos = head.index("Id") + 1, head.index("Consultant's reply") + 1, head.index("Consultant's position") + 1
    claims = {fixed[0]: "Complied", fixed[1]: "Complied", open_[0]: "Complied", open_[1]: "Not agreed"}
    for row in range(2, ws.max_row + 1):
        oid = ws.cell(row=row, column=col_id).value
        if oid in claims:
            ws.cell(row=row, column=col_reply).value = f"Reply to {oid}"
            ws.cell(row=row, column=col_pos).value = claims[oid]
    out = BytesIO()
    wb.save(out)

    sheet = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    up = client.post(f"/api/reviews/{r1}/replies", files={"file": ("returned.xlsx", out.getvalue(), sheet)}).json()
    assert up == {"imported": 4, "unknown": 0, "by_position": {"complied": 3, "not_agreed": 1}}
    assert client.post(f"/api/reviews/{r1}/replies", files={"file": ("notes.txt", b"x", "text/plain")}).status_code == 422

    check = client.get(f"/api/reviews/{r2}/compliance/{r1}").json()
    outcome = {r["id"]: r["outcome"] for r in check["rows"]}
    assert outcome[fixed[0]] == "verified" and outcome[open_[0]] == "not_borne_out" and outcome[open_[1]] == "disputed"
    assert check["counts"]["not_borne_out"] == 1 and check["replies"] == 4
    assert client.get(f"/api/reviews/{r1}/compliance/{r2}").status_code == 422

    # The reply shows on the observation in the resubmission's review.
    seen = next(o for o in client.get(f"/api/reviews/{r2}").json()["result"]["observations"] if o["id"] == open_[0])
    assert seen["reply"]["position"] == "complied" and seen["reply"]["to_revision"] == 1
