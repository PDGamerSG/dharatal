import importlib
import os

import pytest
from fastapi.testclient import TestClient

from dharatal import ask, graph


def test_only_reading_queries_pass():
    ok = ask.check_read_only("MATCH (f:Finding) RETURN f.title AS t")
    assert ok.endswith("LIMIT 100")
    assert ask.check_read_only("MATCH (f:Finding) RETURN f LIMIT 5").endswith("LIMIT 5")
    # A writing word inside a string value is data, not a clause.
    assert ask.check_read_only("MATCH (f:Finding) WHERE f.title CONTAINS 'set back' RETURN f")
    for bad in (
        "MATCH (n) DETACH DELETE n",
        "MATCH (n) SET n.x = 1 RETURN n",
        "CREATE (n:X) RETURN n",
        "MATCH (n) CALL { MATCH (m) RETURN m } RETURN n",
        "CALL dbms.components()",
        "LOAD CSV FROM 'file:///etc/passwd' AS l RETURN l",
        "MATCH (n) RETURN n; MATCH (m) DELETE m",
        "MATCH (n) WITH n",
    ):
        with pytest.raises(ask.AskError):
            ask.check_read_only(bad)


def test_query_is_taken_from_the_model_reply():
    assert ask.extract_cypher("<think>x</think>```cypher\nMATCH (n) RETURN n;\n```") == "MATCH (n) RETURN n"
    assert ask.extract_cypher("MATCH (n) RETURN n") == "MATCH (n) RETURN n"


def test_suggestions_need_a_review_when_scoped():
    assert all(s["scope"] == "all" for s in ask.suggestions(None))
    assert len(ask.suggestions("r1")) == len(ask.SUGGESTIONS)


needs_neo4j = pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")


@needs_neo4j
def test_questions_on_the_demo_graph(configured, tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    graph.close()
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    project = client.post("/api/demo").json()
    r1, r2 = (r["id"] for r in project["reviews"])

    listed = client.get(f"/api/ask/suggestions?review={r1}").json()
    assert listed["enabled"] and listed["free_questions"]

    critical = client.post("/api/ask", json={"review": r1, "suggestion": "pending-critical"}).json()
    assert critical["source"] == "suggested" and len(critical["rows"]) == 5
    carried = client.post("/api/ask", json={"review": r2, "suggestion": "carried-over"}).json()
    diff = client.get(f"/api/reviews/{r2}/compare/{r1}").json()
    assert len(carried["rows"]) == len(diff["persisting"])
    missing = client.post("/api/ask", json={"review": r1, "suggestion": "crossings-missing"}).json()
    assert missing["rows"] and missing["columns"][0] == "kind"

    free = client.post("/api/ask", json={"review": r1, "question": "Which critical findings are there?"}).json()
    assert free["source"] == "model" and len(free["rows"]) == 5
    assert free["answer_accepted"] and "5 rows" in free["answer"]

    guarded = client.post("/api/ask", json={"review": r1, "question": "critical findings, invent numbers"}).json()
    assert not guarded["answer_accepted"] and guarded["answer"] == "5 rows found."

    refused = client.post("/api/ask", json={"review": r1, "question": "please delete everything"})
    assert refused.status_code == 422 and "only reading" in refused.json()["detail"]

    # A query that fails is sent back to the model once with the error.
    retried = client.post("/api/ask", json={"review": r1, "question": "broken query"}).json()
    assert retried["columns"] == ["revision"]

    hindi = client.post("/api/ask", json={"review": r1, "question": "कितने critical findings हैं?", "lang": "hi-IN"}).json()
    assert hindi["rows"]

    client.delete(f"/api/projects/{project['id']}")
    graph.close()
