"""The review graph. Unit tests run always; the Neo4j tests need NEO4J_URI (CI runs a Neo4j service)."""

import importlib
import os

import pytest
from fastapi.testclient import TestClient

from dharatal import graph
from dharatal.pipeline import run_review
from dharatal.synth import generate


@pytest.fixture(scope="module")
def demo_result(tmp_path_factory):
    folder = tmp_path_factory.mktemp("pkg")
    generate(str(folder), seeded=True)
    return run_review(str(folder))


def test_rows_link_findings_documents_and_structures(demo_result):
    project = {"id": "p1", "name": "Test", "particulars": {"nh_number": "753B", "consultant": "Acme Consultants"}}
    review = {"id": "r1", "revision": 1, "label": "R1"}
    data = graph.rows(project, review, demo_result)
    assert data["project"]["consultant"] == "Acme Consultants"
    assert len(data["findings"]) == demo_result["summary"]["total"]
    assert all(f["key"].startswith("p1:") for f in data["findings"])
    docs = {d["key"] for d in data["documents"]}
    assert data["cites"] and all(c["doc"] in docs for c in data["cites"])
    assert data["listed"] and all(x["doc"] in docs for x in data["listed"])
    assert data["concerns"], "some finding should concern a listed structure"
    assert data["served"], "a provided crossing should be served by a structure"
    structure_keys = {s["key"] for s in data["structures"]}
    assert all(c["structure"] in structure_keys for c in data["concerns"])


def test_off_without_configuration(monkeypatch):
    monkeypatch.delenv("NEO4J_URI", raising=False)
    assert graph.status() == {"enabled": False, "connected": False}
    with pytest.raises(graph.GraphError):
        graph.driver()


needs_neo4j = pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")


@needs_neo4j
def test_graph_follows_reviews_decisions_and_deletion(tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    graph.close()
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    assert client.get("/api/health").json()["graph"] is True

    project = client.post("/api/demo").json()
    first, second = project["reviews"]
    status = client.get("/api/graph/status").json()
    assert status["connected"] and status["last_error"] is None and status["findings"] > 0

    overview = client.get(f"/api/reviews/{first['id']}/graph").json()
    assert overview["documents"][0]["findings"] > 0
    assert any(n["type"] == "finding" for n in overview["network"]["nodes"])
    assert any(e["type"] == "CITES" for e in overview["network"]["edges"])

    top = overview["structures"][0]
    trace = client.get(f"/api/reviews/{first['id']}/structures/{top['entity_id']}").json()
    assert trace["listed"] and trace["findings"]
    assert client.get(f"/api/reviews/{first['id']}/structures/nope").status_code == 404

    insights = client.get(f"/api/graph/insights?project={project['id']}").json()
    carried = insights["carried_over"]
    assert all(c["project_id"] == project["id"] for c in carried)
    # The resubmission corrects 10 seeded errors; the rest are carried from R1 to R2.
    diff = client.get(f"/api/reviews/{second['id']}/compare/{first['id']}").json()
    assert len(carried) == len(diff["persisting"])
    assert insights["recurring_checks"]
    card = next(c for c in insights["scorecard"] if c["consultant"] == "Demo Consultants (synthetic)")
    assert card["projects"] >= 1 and card["submissions"] >= 2 and card["carried"] >= len(diff["persisting"])
    assert 0 < card["omission_share"] < 0.2

    oid = carried[0]["observation_id"]
    client.post(f"/api/reviews/{second['id']}/decisions", json={"observation_id": oid, "status": "accepted", "remark": "ok"})
    import time

    for _ in range(50):  # the graph follows a decision in the background
        insights = client.get(f"/api/graph/insights?project={project['id']}").json()
        if next(c for c in insights["carried_over"] if c["observation_id"] == oid)["status"] == "accepted":
            break
        time.sleep(0.1)
    else:
        pytest.fail("the decision did not reach the graph")

    # Rebuilding from the store gives the same graph.
    before = client.get("/api/graph/status").json()["findings"]
    assert client.post("/api/graph/sync").json()["findings"] == before

    client.delete(f"/api/projects/{project['id']}")
    from dharatal.graph import _read

    def left() -> int:
        return _read("MATCH (n) WHERE n.project_id = $pid OR n.id = $pid RETURN count(n) AS n", pid=project["id"])[0]["n"]

    for _ in range(50):
        if left() == 0:
            break
        time.sleep(0.1)
    assert left() == 0
    graph.close()
