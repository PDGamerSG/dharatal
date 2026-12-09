import base64
import importlib

from fastapi.testclient import TestClient

from dharatal import graph


def test_password_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DHARATAL_PASSWORD", "s3cret")
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    assert client.get("/api/health").status_code == 200
    denied = client.get("/api/projects")
    assert denied.status_code == 401 and "Basic" in denied.headers["www-authenticate"]
    wrong = base64.b64encode(b"nhai:nope").decode()
    assert client.get("/api/projects", headers={"Authorization": f"Basic {wrong}"}).status_code == 401
    right = base64.b64encode(b"anyone:s3cret").decode()
    assert client.get("/api/projects", headers={"Authorization": f"Basic {right}"}).status_code == 200
    monkeypatch.delenv("DHARATAL_PASSWORD")
    assert client.get("/api/projects").status_code == 200


def test_graph_address_from_render_host(monkeypatch):
    monkeypatch.delenv("NEO4J_URI", raising=False)
    monkeypatch.delenv("NEO4J_HOST", raising=False)
    assert graph.uri() is None and not graph.configured()
    monkeypatch.setenv("NEO4J_HOST", "dharatal-neo4j")
    assert graph.uri() == "bolt://dharatal-neo4j:7687"
    monkeypatch.setenv("NEO4J_URI", "neo4j+s://x.databases.neo4j.io")
    assert graph.uri() == "neo4j+s://x.databases.neo4j.io"


def test_services_report_and_probe(configured, tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("NEO4J_URI", raising=False)
    monkeypatch.delenv("NEO4J_HOST", raising=False)
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    out = client.get("/api/services").json()
    assert out["sarvam"]["configured"] and out["graph"] == {"enabled": False, "connected": False}
    assert out["storage"]["free_gb"] > 0 and "probe" not in out["sarvam"]
    probed = client.get("/api/services?probe=true").json()
    assert probed["sarvam"]["probe"]["ok"] and probed["language_model"]["probe"]["ok"]
