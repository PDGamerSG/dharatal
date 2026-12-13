"""The proof: every check with its clause and its benchmark score."""

import importlib
import time

from fastapi.testclient import TestClient

from dharatal import proof


def test_every_check_is_listed_with_a_basis_and_its_score(tmp_path):
    data = proof.build(seeds=[7], work_dir=str(tmp_path))
    assert data["seeded_errors"] == data["detected"] == data["errors_per_package"]
    assert data["false_alarms_on_clean"] == 0
    ids = [c["check_id"] for c in data["checks"]]
    assert len(ids) == len(set(ids)) >= 80
    assert all(c["clause"] for c in data["checks"])
    geo13 = next(c for c in data["checks"] if c["check_id"] == "GEO-13")
    assert geo13["clause"].startswith("IRC:SP:84-2019") and geo13["seeded"] >= 1 and geo13["detected"] == geo13["seeded"]
    assert sum(c["seeded"] for c in data["checks"]) == data["seeded_errors"]


def test_the_api_builds_the_proof_once_and_caches_it(tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    import dharatal.api.app as module

    importlib.reload(module)
    calls = []

    def fake_build():
        calls.append(1)
        return {"seeded_errors": 2, "detected": 2, "checks": []}

    monkeypatch.setattr(module.proof, "build", fake_build)
    client = TestClient(module.app)
    first = client.get("/api/proof")
    assert first.status_code in (200, 202)
    for _ in range(50):
        answer = client.get("/api/proof")
        if answer.status_code == 200:
            break
        time.sleep(0.05)
    assert answer.json()["status"] == "done" and answer.json()["detected"] == 2
    assert calls == [1]
    assert list(tmp_path.glob("proof-*.json"))
