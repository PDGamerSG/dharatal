import importlib

from fastapi.testclient import TestClient


def test_portfolio_builds_a_workload_once(tmp_path, monkeypatch):
    """The synthetic packages carry officer decisions, an issued letter and consultant replies, and are built once."""
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    built = client.post("/api/demo/portfolio").json()
    assert len(built["built"]) == len(module.PORTFOLIO) == built["projects"]

    again = client.post("/api/demo/portfolio").json()
    assert again == {"built": [], "projects": len(module.PORTFOLIO)}

    projects = {p["name"]: p for p in client.get("/api/projects").json()}
    assert all(p["name"].startswith("Synthetic package") for p in projects.values())
    assert all(r["status"] == "done" for p in projects.values() for r in p["reviews"])

    logs = {name: client.get(f"/api/projects/{p['id']}").json()["decision_log"] for name, p in projects.items()}
    issued = [name for name, log in logs.items() if any(e["status"] == "issued" for e in log)]
    assert len(issued) == 1
    statuses = {e["status"] for log in logs.values() for e in log}
    assert {"accepted", "rejected", "referred", "issued"} <= statuses
    assert all(e["remark"] for log in logs.values() for e in log if e["status"] == "rejected")
    untouched = [name for name, log in logs.items() if not log]
    assert len(untouched) == 1

    resubmitted = [p for p in projects.values() if len(p["reviews"]) == 2]
    assert len(resubmitted) == 1
    r1, r2 = (r["id"] for r in resubmitted[0]["reviews"])
    compliance = client.get(f"/api/reviews/{r2}/compliance/{r1}").json()
    assert compliance["replies"] > 0
    assert compliance["counts"].get("not_borne_out", 0) > 0  # "complied" claims the checks still find

    board = client.get("/api/board").json()
    assert len(board["projects"]) == len(module.PORTFOLIO)
