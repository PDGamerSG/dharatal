"""Shared fixtures: a stand-in for the Sarvam API on a free local port."""

import socket
import threading
import time

import pytest


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def sarvam():
    import uvicorn

    from tests import sarvam_stub

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(sarvam_stub.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield sarvam_stub, f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def configured(monkeypatch, sarvam):
    stub, url = sarvam
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setenv("DHARATAL_SARVAM_URL", url)
    for k in ("DHARATAL_LLM_URL", "DHARATAL_LLM_KEY", "DHARATAL_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    stub.calls.clear()
    return stub
