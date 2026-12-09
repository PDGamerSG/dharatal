import importlib
import socket
import threading
import time

import pytest
from fastapi.testclient import TestClient

from dharatal import lang, llm


def test_number_guard_handles_indian_digits_and_counts():
    assert lang.numbers("त्रिज्या १८० मी., 9+250") == ["180", "250", "9"]
    assert lang.same_numbers("Radius 180 m at 9+250", "9+250 पर त्रिज्या 180 मी.")[0]
    ok, reason = lang.same_numbers("Radius 180 m at 9+250", "9+250 पर त्रिज्या 190 मी.")
    assert not ok and "missing 180" in reason and "added 190" in reason
    assert not lang.same_numbers("2 x 25 m", "25 मी.")[0]


def test_chunks_stay_under_the_limit_and_keep_the_text():
    text = ("The vertical clearance of the underpass at 5+293 is 5.0 m. " * 40).strip()
    parts = lang._chunks(text)
    assert len(parts) > 1 and all(len(p) <= lang.CHUNK for p in parts)
    assert " ".join(parts).split() == text.split()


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


class MemoryCache:
    def __init__(self):
        self.data = {}

    def get_translation(self, key):
        return self.data.get(key)

    def put_translation(self, key, lang_code, source, text):
        self.data[key] = text


def test_off_without_a_key(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    assert not lang.configured()
    with pytest.raises(lang.LanguageError):
        lang.translate("Radius 180 m", "hi-IN")


def test_translation_is_cached_and_guarded(configured):
    cache = MemoryCache()
    obs = {
        "id": "abc",
        "title": "Radius 180 m at 9+250 is below 250 m.",
        "detail": "Radius 180 m at 9+250 is below 250 m.",
        "action": "MANGLE the curve to 250 m radius.",
    }
    out = lang.translate_observation(obs, "hi-IN", cache)
    assert out["fields"]["title"].startswith("हिन्दी:")
    assert out["fields"]["detail"] == out["fields"]["title"]
    assert out["fields"]["action"] == obs["action"] and "action" in out["rejected"]
    assert not out["accepted"]
    first = configured.calls.count("translate")
    lang.translate_observation(obs, "hi-IN", cache)
    # The accepted title comes from the cache; only the rejected action is asked again.
    assert configured.calls.count("translate") == first + 1


def test_speech_and_dictation(configured):
    audio = lang.speak("Radius 180 m", "hi-IN")
    assert audio[:4] == b"RIFF"
    assert lang.transcribe(b"x" * 10, "remark.webm", "hi-IN")["transcript"].startswith("Verified")


def test_sarvam_chat_words_an_observation(configured):
    assert llm.configured() and llm.provider() == "Sarvam AI"
    obs = {
        "title": "Radius 180 m at 9+250 is below 250 m",
        "detail": "Radius 180 m.",
        "severity": "critical",
        "requirement": {"ref": "IRC:SP:84-2019, Table 2.6", "text": "absolute 250 m"},
        "action": "Redesign the curve.",
        "evidence": [],
    }
    out = llm.reword(obs)
    assert out["accepted"] and "<think>" not in out["wording"]


def test_api_language_endpoints(configured, tmp_path, monkeypatch):
    monkeypatch.setenv("DHARATAL_DATA_DIR", str(tmp_path))
    import dharatal.api.app as module

    importlib.reload(module)
    client = TestClient(module.app)
    assert client.get("/api/health").json()["languages"] is True
    first = client.post("/api/demo").json()["reviews"][0]["id"]
    oid = client.get(f"/api/reviews/{first}").json()["result"]["observations"][0]["id"]

    t = client.post(f"/api/reviews/{first}/observations/{oid}/translation", json={"lang": "hi-IN"}).json()
    assert t["lang"] == "hi-IN" and t["fields"]["title"].startswith("हिन्दी:")
    assert client.post(f"/api/reviews/{first}/observations/{oid}/translation", json={"lang": "xx"}).status_code == 422

    wav = client.post(f"/api/reviews/{first}/observations/{oid}/speech", json={"lang": "hi-IN"})
    assert wav.status_code == 200 and wav.content[:4] == b"RIFF"

    text = client.post("/api/transcribe", files={"file": ("r.webm", b"abc", "audio/webm")}, data={"lang": "hi-IN"}).json()
    assert text["transcript"].startswith("Verified")

    letter = client.get(f"/api/reviews/{first}/export/letter.docx?lang=hi-IN")
    assert letter.status_code == 200 and "-hi-observation-letter" in letter.headers["content-disposition"]
    from io import BytesIO

    from docx import Document

    body = "\n".join(c.text for table in Document(BytesIO(letter.content)).tables for row in table.rows for c in row.cells)
    assert "हिन्दी:" in body

    monkeypatch.delenv("SARVAM_API_KEY")
    # Accepted translations stay readable from the cache; a new language needs the service.
    assert client.post(f"/api/reviews/{first}/observations/{oid}/translation", json={"lang": "hi-IN"}).status_code == 200
    assert client.post(f"/api/reviews/{first}/observations/{oid}/translation", json={"lang": "ta-IN"}).status_code == 503
