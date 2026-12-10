import importlib
import json
import socket
import threading
import time

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from dharatal import hooks


@pytest.fixture
def receiver():
    import uvicorn

    app = FastAPI()
    got: list[tuple[dict, bytes]] = []

    @app.post("/hook")
    async def hook(request: Request):
        got.append((dict(request.headers), await request.body()))
        return {"ok": True}

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/hook", got
    server.should_exit = True
    thread.join(5)


def _wait(got, n):
    for _ in range(100):
        if len(got) >= n:
            return
        time.sleep(0.05)
    raise AssertionError(f"expected {n} deliveries, got {len(got)}")


def test_signed_events_for_reviews_and_decisions(receiver, tmp_path, monkeypatch):
    url, got = receiver
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DHARATAL_WEBHOOK_URL", url)
    monkeypatch.setenv("DHARATAL_WEBHOOK_SECRET", "s3cret-for-tests")
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    r1 = client.post("/api/demo").json()["reviews"][0]["id"]
    _wait(got, 2)
    headers, body = got[0]
    assert headers["x-dharatal-signature"] == hooks.sign(body, "s3cret-for-tests")
    event = json.loads(body)
    assert event["event"] == "review.completed" and event["data"]["summary"]["total"] > 30
    assert event["data"]["links"]["register"].endswith("/export/register.xlsx")

    oid = client.get(f"/api/reviews/{r1}").json()["result"]["observations"][0]["id"]
    client.post(f"/api/reviews/{r1}/decisions", json={"observation_id": oid, "status": "accepted", "officer": "EE"})
    _wait(got, 3)
    decision = json.loads(got[2][1])
    assert decision["event"] == "decision.recorded" and decision["data"]["observation_id"] == oid
    assert len(decision["data"]["log_head"]) == 64
    assert client.get("/api/services").json()["integration"]["delivered"] >= 3


def test_api_token_opens_the_api_but_not_the_pages(tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DHARATAL_PASSWORD", "pw")
    monkeypatch.setenv("DHARATAL_API_TOKENS", "short, a-long-machine-token-123")
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    assert client.get("/api/projects", headers={"Authorization": "Bearer a-long-machine-token-123"}).status_code == 200
    assert client.get("/api/projects", headers={"Authorization": "Bearer short"}).status_code == 401  # too short to count
    assert client.get("/api/projects", headers={"Authorization": "Bearer wrong-token-0000000"}).status_code == 401
