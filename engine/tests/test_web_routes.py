import importlib

from fastapi.testclient import TestClient


def test_pages_fall_back_to_the_workbench_and_api_misses_stay_json(tmp_path, monkeypatch):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html><title>Dharatal</title>")
    (web / "assets" / "app.js").write_text("console.log(1)")
    (web / "stone.svg").write_text("<svg/>")
    monkeypatch.setenv("DHARATAL_WEB_DIR", str(web))
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path / "data"))
    import dharatal.api.app as module

    client = TestClient(importlib.reload(module).app)

    for page in ("/", "/board", "/reviews/abc123", "/projects/abc123", "/no/such/page"):
        r = client.get(page)
        assert r.status_code == 200 and "<title>Dharatal</title>" in r.text, page
        assert r.headers["cache-control"] == "no-cache"
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/stone.svg").headers["content-type"].startswith("image/svg")

    for miss in ("/api", "/api/nope", "/api/reviews/abc/nope"):
        r = client.get(miss)
        assert r.status_code == 404 and r.json() == {"detail": "Not found"}, miss
    assert client.get("/api/reviews/zzz").status_code == 404
    assert "Dharatal" in client.get("/../../etc/passwd").text
