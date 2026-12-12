"""A stand-in for the Sarvam AI API, for tests and the end-to-end run.

It answers the four calls Dharatal makes with predictable output. A translation
is the input with a Hindi prefix, so numbers survive; an input that contains
"MANGLE" comes back with one number changed, to exercise the number guard.

    python tests/sarvam_stub.py 8765
"""

from __future__ import annotations

import base64
import io
import re
import sys
import wave

import zipfile

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import Response

app = FastAPI()
calls: list[str] = []


def _check(key: str | None) -> None:
    if not key:
        raise HTTPException(403, {"error": {"message": "Invalid API key"}})


def _wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 800)
    return buf.getvalue()


@app.post("/translate")
def translate(body: dict, api_subscription_key: str | None = Header(None)) -> dict:
    _check(api_subscription_key)
    calls.append("translate")
    text = body["input"]
    calls.append(f"translate:{body.get('model')}")
    if "SLIP" in text and body.get("model") == "mayura:v1":
        # The first model drops a decimal; the second gets it right.
        text = re.sub(r"(\d+)\.\d+", r"\1", text, count=1)
    if "MANGLE" in text:
        text = re.sub(r"\d+", lambda m: str(int(m.group()) + 1), text, count=1)
    return {"request_id": "stub", "translated_text": f"हिन्दी: {text}", "source_language_code": body["source_language_code"]}


@app.post("/text-to-speech")
def tts(body: dict, api_subscription_key: str | None = Header(None)) -> dict:
    _check(api_subscription_key)
    calls.append("tts")
    return {"request_id": "stub", "audios": [base64.b64encode(_wav()).decode()]}


@app.post("/speech-to-text")
async def stt(
    file: UploadFile = File(...),
    model: str = Form(...),
    language_code: str = Form(...),
    mode: str = Form("transcribe"),
    api_subscription_key: str | None = Header(None),
) -> dict:
    _check(api_subscription_key)
    calls.append("stt")
    size = len(await file.read())
    return {"request_id": "stub", "transcript": f"Verified on the drawing ({size} bytes)", "language_code": "hi-IN"}


CYPHER_REPLIES = {
    # A question that names a known word gets a fixed query, so that tests can predict the rows.
    "critical": "MATCH (r:Review {id: $review})-[:RAISED]->(f:Finding) WHERE f.severity = 'critical' "
    "RETURN f.check_id AS check, f.title AS finding ORDER BY check",
    "delete": "MATCH (n) DETACH DELETE n",
    "broken": "MATCH (r:Review {id: $review}) RETURN r.revision / 0 AS x",
}


def _reply(text: str) -> dict:
    return {"choices": [{"message": {"content": text}}]}


@app.post("/v1/chat/completions")
def chat(body: dict, authorization: str | None = Header(None)) -> dict:
    _check(authorization)
    calls.append("chat")
    system = body["messages"][0]["content"]
    facts = body["messages"][-1]["content"]
    if "Cypher" in system:
        question = facts.splitlines()[0].lower()
        if "previous query failed" in facts:
            return _reply("```cypher\nMATCH (r:Review {id: $review}) RETURN r.revision AS revision\n```")
        for word, query in CYPHER_REPLIES.items():
            if word in question:
                return _reply(f"<think>schema</think>```cypher\n{query}\n```")
        return _reply("```cypher\nMATCH (r:Review {id: $review})-[:RAISED]->(f:Finding) RETURN count(f) AS findings\n```")
    if "rows a database returned" in system:
        rows = re.search(r"Rows \((\d+)\)", facts)
        n = rows.group(1) if rows else "0"
        if "invent" in facts.lower():
            return _reply(f"There are {n} rows and 999 more.")
        return _reply(f"The graph returned {n} rows for this question.")
    title = facts.splitlines()[0].removeprefix("Finding: ")
    return {"choices": [{"message": {"content": f"<think>planning</think>It is observed that: {title}"}}]}


# A scanned annexure as Sarvam Vision would return it: a heading, a sentence and a pipe table.
OCR_MARKDOWN = """## Annexure 7: Scanned list of minor bridges

The design speed adopted for the project highway is 80 km/h.

**Table 7.1: Minor bridges (scanned)**

| S. No. | Design Chainage (km) | Type of Structure | Span Arrangement (m) | Total Length (m) |
|---|---|---|---|---|
| 1 | 1+550 | Minor Bridge | 3 x 25.0 | 75.0 |
| 2 | 9+990 | Minor Bridge | 2 x 15.0 | 30.0 |
"""
jobs: dict[str, int] = {}


@app.post("/doc-ai/v1/job/parse")
async def ocr_parse(file: UploadFile = File(...), language: str = Form(...), output_format: str = Form(...),
                    api_subscription_key: str | None = Header(None)) -> dict:
    _check(api_subscription_key)
    calls.append("ocr")
    job = f"job{len(jobs) + 1}"
    jobs[job] = len(await file.read())
    return {"job_id": job, "status": "pending"}


@app.get("/doc-ai/v1/job/{job}/status")
def ocr_status(job: str, api_subscription_key: str | None = Header(None)) -> dict:
    _check(api_subscription_key)
    return {"job_id": job, "status": "completed", "usage": {"pages_total": 1, "pages_processed": 1}}


@app.get("/doc-ai/v1/job/{job}/download-url")
def ocr_download_url(job: str, request: Request, api_subscription_key: str | None = Header(None)) -> dict:
    _check(api_subscription_key)
    return {"method": "GET", "url": str(request.base_url) + f"files/{job}.zip", "expires_at": "", "headers": {}}


@app.get("/files/{job}.zip")
def ocr_file(job: str) -> Response:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("document.md", OCR_MARKDOWN)
        zf.writestr("manifest.json", "{}")
    return Response(buf.getvalue(), media_type="application/zip")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8765, log_level="warning")
