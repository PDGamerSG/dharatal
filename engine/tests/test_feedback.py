import importlib

from fastapi.testclient import TestClient


def test_officer_decisions_give_precision_per_check(tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    assert client.get("/api/feedback").json() == {"checks": [], "accepted": 0, "rejected": 0, "referred": 0, "precision": None}

    first = client.post("/api/demo").json()["reviews"][0]["id"]
    observations = client.get(f"/api/reviews/{first}").json()["result"]["observations"]
    by_check: dict[str, list[str]] = {}
    for o in observations:
        by_check.setdefault(o["check_id"], []).append(o["id"])
    noisy = next(c for c, ids in by_check.items() if len(ids) >= 3)
    good = next(c for c, ids in by_check.items() if c != noisy)

    def decide(ids, status, remark=""):
        r = client.post(f"/api/reviews/{first}/decisions", json={"observation_ids": ids, "status": status, "remark": remark, "officer": "EE"})
        assert r.status_code == 200

    decide(by_check[noisy][:3], "rejected", "Value is read from the wrong column")
    decide(by_check[good][:1], "accepted")
    decide(by_check[good][1:2], "referred")
    # Undoing a decision takes it out of the count.
    decide(by_check[noisy][2:3], "pending_review")

    out = client.get("/api/feedback").json()
    rows = {c["check_id"]: c for c in out["checks"]}
    assert rows[noisy]["rejected"] == 2 and rows[noisy]["precision"] == 0.0
    assert rows[noisy]["recent_rejections"][0]["remark"] == "Value is read from the wrong column"
    assert rows[good]["accepted"] == 1 and rows[good]["precision"] == 1.0
    assert out["accepted"] == 1 and out["rejected"] == 2 and out["precision"] == round(1 / 3, 3)
    assert out["checks"][0]["check_id"] == noisy  # lowest precision first

    decide(by_check[noisy][2:3], "rejected", "Again wrong")
    assert client.get("/api/feedback").json()["checks"][0]["needs_attention"] is True
