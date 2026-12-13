"""HTTP API and static host for the review workbench."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .. import __version__, ask as asking, graph, hooks, lang, llm, ocr, proof, replies as replying
from ..checks.code import in_force_from, in_force_to, load_rules
from ..export.dates import review_day
from ..export.kml import kml as findings_kml
from ..export.letter import write_letter
from ..export.site import write_site_sheet
from ..export.note import paragraphs as note_paragraphs, write_note
from ..export.register import write_register
from ..extract.lexicon import load_pack
from ..ingest import SUPPORTED
from ..pipeline import run_review
from ..store import Store, now as store_now
from ..synth import generate

REPO = Path(__file__).resolve().parents[3]
DATA_DIR = os.environ.get("DHARATAL_DATA_DIR", str(REPO / "data"))
WEB_DIR = os.environ.get("DHARATAL_WEB_DIR", str(REPO / "web" / "dist"))
MAX_FILE_BYTES = 800 * 1024 * 1024
RESUBMISSION_FIXED = {"S01", "S04", "S06", "S09", "S11", "S13", "S18", "S21", "S23", "S26"}

app = FastAPI(title="Dharatal", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("DHARATAL_CORS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
store = Store(DATA_DIR)


@app.middleware("http")
async def password_gate(request: Request, call_next):
    """With DHARATAL_PASSWORD set, every page and call except the health check asks for it (HTTP Basic)."""
    password = os.environ.get("DHARATAL_PASSWORD")
    if not password or request.url.path == "/api/health":
        return await call_next(request)
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer ") and request.url.path.startswith("/api/"):
        # A machine client (a portal or a data lake) with one of DHARATAL_API_TOKENS.
        given = header[7:].strip()
        if any(hmac.compare_digest(given.encode(), t.encode()) for t in hooks.tokens()):
            return await call_next(request)
    if header.lower().startswith("basic "):
        try:
            _, _, given = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except Exception:
            given = ""
        if hmac.compare_digest(given.encode(), password.encode()):
            return await call_next(request)
    return Response("Sign in to Dharatal.", status_code=401, headers={"WWW-Authenticate": 'Basic realm="Dharatal", charset="UTF-8"'})
_SAFE = re.compile(r"[^A-Za-z0-9 ._()&+\-]")


def _safe_name(name: str) -> str:
    base = os.path.basename(name.replace("\\", "/"))
    return _SAFE.sub("_", base).strip(" .") or "file"


def _review_or_404(rid: str, with_result: bool = True) -> dict[str, Any]:
    review = store.review(rid, with_result=with_result)
    if review is None:
        raise HTTPException(404, "Review not found")
    return review


_graph_state: dict[str, Any] = {"last_error": None, "last_sync": None}


def _to_graph(fn, *args: Any, wait: bool = False) -> None:
    """Mirror a change into the review graph. The graph is a projection: a failure is reported, never fatal."""
    if not graph.configured():
        return

    def work() -> None:
        try:
            fn(*args)
            _graph_state["last_error"] = None
            _graph_state["last_sync"] = store_now()
        except Exception as exc:
            _graph_state["last_error"] = f"{type(exc).__name__}: {exc}"[:300]

    if wait:
        work()
    else:
        threading.Thread(target=work, daemon=True).start()


def _sync_review(rid: str) -> None:
    review = store.review(rid)
    if not review or "result" not in review:
        return
    project = store.project(review["project_id"])
    graph.sync_review(project, review, review["result"], store.decisions(review["project_id"]))


def _emit_review(event: str, rid: str, message: str | None = None) -> None:
    if not hooks.configured():
        return
    r = store.review(rid)
    p = store.project(r["project_id"]) if r else None
    if not r or not p:
        return
    data: dict[str, Any] = {
        "project": {"id": p["id"], "name": p["name"], "nh_number": p["particulars"].get("nh_number"),
                    "consultant": p["particulars"].get("consultant")},
        "review": {"id": r["id"], "revision": r["revision"], "label": r["label"], "status": r["status"]},
        "links": {"review": f"/reviews/{r['id']}", "register": f"/api/reviews/{r['id']}/export/register.xlsx",
                  "letter": f"/api/reviews/{r['id']}/export/letter.docx", "result": f"/api/reviews/{r['id']}/export/result.json"},
    }
    if "result" in r:
        data["summary"] = r["result"]["summary"]
        data["coverage"] = r["result"]["coverage"]
    if message:
        data["message"] = message
    hooks.emit(event, data)


def _start(rid: str, folder: str, particulars: dict[str, Any], wait: bool = False) -> None:
    def work() -> None:
        try:
            result = run_review(
                folder,
                particulars=particulars,
                allow_network=os.environ.get("DHARATAL_GROUND", "").lower() == "online",
                progress=lambda message, fraction: store.set_progress(rid, "running", fraction, message),
            )
            store.set_result(rid, result)
        except Exception as exc:  # report the failure to the officer, do not hide it
            store.set_progress(rid, "failed", 1.0, f"{type(exc).__name__}: {exc}")
            _emit_review("review.failed", rid, message=f"{type(exc).__name__}: {exc}"[:300])
            return
        _emit_review("review.completed", rid)
        _to_graph(_sync_review, rid, wait=wait)

    store.set_progress(rid, "running", 0.01, "Starting")
    if wait:
        work()
    else:
        threading.Thread(target=work, daemon=True).start()


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "version": __version__,
        "language_model": llm.configured(),
        "language_model_provider": llm.provider(),
        "languages": lang.configured(),
        "graph": graph.configured(),
        "ocr": ocr.configured(),
    }


@app.get("/api/services")
def services(probe: bool = False) -> dict[str, Any]:
    """Which optional services are on, and with ``probe=true`` whether each answers now."""
    def timed(fn) -> dict[str, Any]:
        import time as _t

        t0 = _t.time()
        try:
            detail = fn()
            return {"ok": True, "ms": round((_t.time() - t0) * 1000), "detail": detail}
        except Exception as exc:
            return {"ok": False, "ms": round((_t.time() - t0) * 1000), "detail": f"{type(exc).__name__}: {str(exc)[:160]}"}

    usage = shutil.disk_usage(DATA_DIR)
    out: dict[str, Any] = {
        "version": __version__,
        "deployment": {
            "render": os.environ.get("RENDER") == "true",
            "service": os.environ.get("RENDER_SERVICE_NAME"),
            "commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:12] or None,
            "sign_in": bool(os.environ.get("DHARATAL_PASSWORD")),
        },
        "storage": {
            "projects": len(store.projects()),
            "free_gb": round(usage.free / 1e9, 1),
            "total_gb": round(usage.total / 1e9, 1),
        },
        "sarvam": {
            "configured": lang.configured(),
            "translation": lang.configured(),
            "speech": lang.configured(),
            "ocr": ocr.configured(),
            "ocr_max_pages": ocr.max_pages() if ocr.configured() else None,
        },
        "language_model": {"configured": llm.configured(), "provider": llm.provider()},
        "graph": graph.status(),
        "ground": {"online": os.environ.get("DHARATAL_GROUND", "").lower() == "online" and bool(os.environ.get("DHARATAL_OVERPASS_URL"))},
        "integration": {**hooks.status(), "api_tokens": len(hooks.tokens())},
    }
    if probe:
        if lang.configured():
            out["sarvam"]["probe"] = timed(lambda: lang.translate("Radius 180 m at 9+250.", "hi-IN")["reason"])
        if graph.configured():
            out["graph"]["probe"] = timed(lambda: f"{graph.status().get('findings', 0)} findings")
        if llm.configured():
            out["language_model"]["probe"] = timed(lambda: "answered" if llm.reword({
                "title": "Radius 180 m at 9+250 is below 250 m", "detail": "Radius 180 m.", "severity": "critical",
                "requirement": {"ref": "IRC:SP:84-2019", "text": "absolute 250 m"}, "action": "Redesign the curve.", "evidence": [],
            }, timeout=60.0)["accepted"] else "answer set aside by the number guard")
    return out


def _language_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except lang.LanguageError as exc:
        raise HTTPException(503 if not lang.configured() else 502, str(exc))


def _observation_or_404(rid: str, oid: str) -> dict[str, Any]:
    r = _review_or_404(rid)
    obs = next((o for o in r.get("result", {}).get("observations", []) if o["id"] == oid), None)
    if obs is None:
        raise HTTPException(404, "Observation not found")
    return obs


def _language_or_422(code: str) -> str:
    if code not in lang.LANGUAGES:
        raise HTTPException(422, f"Unsupported language: {code}")
    return code


@app.get("/api/languages")
def languages() -> dict[str, Any]:
    return lang.status()


@app.post("/api/reviews/{rid}/observations/{oid}/translation")
def translate_observation(rid: str, oid: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    code = _language_or_422(str(payload.get("lang", "")))
    return _language_call(lang.translate_observation, _observation_or_404(rid, oid), code, store)


@app.post("/api/reviews/{rid}/observations/{oid}/speech")
def observation_speech(rid: str, oid: str, payload: dict[str, Any] = Body(...)) -> Response:
    """The observation read aloud: title and compliance action, in the chosen language."""
    code = _language_or_422(str(payload.get("lang", "en-IN")))
    obs = _observation_or_404(rid, oid)
    if code == "en-IN":
        fields = {"title": obs["title"], "action": obs["action"]}
    else:
        fields = _language_call(lang.translate_observation, obs, code, store)["fields"]
    audio = _language_call(lang.speak, f"{fields['title']} {fields['action']}", code)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/speech")
def speech(payload: dict[str, Any] = Body(...)) -> Response:
    """A short text read aloud, such as the answer to a question."""
    code = _language_or_422(str(payload.get("lang", "en-IN")))
    text = str(payload.get("text", "")).strip()
    if not text or len(text) > 800:
        raise HTTPException(422, "Give a text of at most 800 characters")
    return Response(_language_call(lang.speak, text, code), media_type="audio/wav")


@app.post("/api/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    lang_code: str = Form("unknown", alias="lang"),
    english: bool = Form(False),
) -> dict[str, Any]:
    """A dictated remark (up to 30 seconds) as text, for the officer's decision."""
    if lang_code != "unknown":
        _language_or_422(lang_code)
    audio = await file.read()
    if len(audio) > 10 * 1024 * 1024:
        raise HTTPException(413, "The recording is too long")
    return _language_call(lang.transcribe, audio, _safe_name(file.filename or "remark.webm"), lang_code, english)


@app.get("/api/projects")
def projects() -> list[dict[str, Any]]:
    return store.projects()


@app.post("/api/projects")
def create_project(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(422, "A project name is required")
    particulars = {
        k: payload[k]
        for k in ("nh_number", "lanes", "terrain", "start_chainage_km", "length_km", "alignment_reversed", "consultant", "dpr_date")
        if payload.get(k) not in (None, "")
    }
    if "nh_number" in particulars:
        particulars["nh_number"] = normal_nh(particulars["nh_number"])
        if not particulars["nh_number"]:
            del particulars["nh_number"]
    return store.create_project(name, particulars)


def normal_nh(value: object) -> str:
    """``NH-753B``, ``nh 753b`` and ``753B`` are one highway: ``753B``."""
    return re.sub(r"^\s*N\.?\s*H\.?\s*[-:]?\s*", "", str(value), flags=re.I).strip().upper()


@app.get("/api/projects/{pid}")
def project(pid: str) -> dict[str, Any]:
    p = store.project(pid)
    if p is None:
        raise HTTPException(404, "Project not found")
    p["decision_log"] = store.decision_log(pid)[:200]
    p["log_check"] = store.verify_log(pid)
    return p


@app.get("/api/projects/{pid}/decision-log/verify")
def verify_decision_log(pid: str) -> dict[str, Any]:
    """Recompute the hash chain of the project's decision log."""
    if store.project(pid) is None:
        raise HTTPException(404, "Project not found")
    return store.verify_log(pid)


@app.delete("/api/projects/{pid}")
def delete_project(pid: str) -> dict[str, bool]:
    if store.project(pid) is None:
        raise HTTPException(404, "Project not found")
    shutil.rmtree(os.path.join(DATA_DIR, "submissions", pid), ignore_errors=True)
    store.delete_project(pid)
    _to_graph(graph.delete_project, pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/reviews")
async def upload_review(pid: str, files: list[UploadFile] = File(...), label: str = Form("")) -> dict[str, Any]:
    p = store.project(pid)
    if p is None:
        raise HTTPException(404, "Project not found")
    review = store.create_review(pid, label or None)
    folder = review["folder"]
    kept = 0
    for upload in files:
        name = _safe_name(upload.filename or "file")
        if name.lower().endswith(".zip"):
            with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
                shutil.copyfileobj(upload.file, tmp)
            try:
                with zipfile.ZipFile(tmp.name) as zf:
                    for info in zf.infolist():
                        inner = _safe_name(info.filename)
                        if info.is_dir() or not inner.lower().endswith(SUPPORTED) or info.file_size > MAX_FILE_BYTES:
                            continue
                        with zf.open(info) as src, open(os.path.join(folder, inner), "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        kept += 1
            except zipfile.BadZipFile:
                raise HTTPException(422, f"{name} is not a readable zip file")
            finally:
                os.unlink(tmp.name)
            continue
        if not name.lower().endswith(SUPPORTED) and name != "ground_layer.json":
            continue
        with open(os.path.join(folder, name), "wb") as dst:
            shutil.copyfileobj(upload.file, dst)
        kept += 1
    if kept == 0:
        raise HTTPException(422, "No supported file in the upload (PDF, XLSX, KML, KMZ, or a zip of these)")
    _start(review["id"], folder, p["particulars"])
    return store.review(review["id"], with_result=False)


DEMO_NAME = "Demo: synthetic DPR on the open-map centre line of NH-753B"
_demo_lock = threading.Lock()


@app.post("/api/demo")
def demo() -> dict[str, Any]:
    """A synthetic DPR with seeded errors, and a resubmission in which some are corrected.

    With DHARATAL_DEMO_REUSE=1 (the open hosted site) a finished demo project is returned instead of
    building another, so visitors who press the button do not fill the site with copies."""
    with _demo_lock:
        if os.environ.get("DHARATAL_DEMO_REUSE") == "1":
            for existing in store.projects():
                reviews = existing["reviews"]
                if existing["name"] == DEMO_NAME and len(reviews) >= 2 and all(r["status"] == "done" for r in reviews):
                    return store.project(existing["id"])
        return _build_demo()


def _build_demo() -> dict[str, Any]:
    p = store.create_project(
        DEMO_NAME,
        {"nh_number": "753B", "lanes": 4, "terrain": "plain_rolling", "consultant": "Demo Consultants (synthetic)"},
    )
    first = store.create_review(p["id"], "R1: first submission (synthetic, seeded errors)")
    generate(first["folder"], seeded=True)
    _start(first["id"], first["folder"], p["particulars"], wait=True)
    second = store.create_review(p["id"], "R2: resubmission (10 errors corrected)")
    generate(second["folder"], seeded=True, skip=RESUBMISSION_FIXED)
    _start(second["id"], second["folder"], p["particulars"], wait=True)
    return store.project(p["id"])


# ---- a synthetic portfolio, so the hosted site shows a PIU's workload and not one project ----
# Every package is built from the same open-map centre line of NH-753B with a different seed and a
# different set of seeded errors left in; names say so. Officers and consultants are invented.
PORTFOLIO: list[dict[str, Any]] = [
    {
        "name": "Synthetic package B: four-laning on the NH-753B centre line (seed 11)",
        "consultant": "Meridian Infra Consultants (synthetic)",
        "officer": "A. Sharma, DGM (Tech), PIU Nagpur",
        "seed": 11,
        "fixed": set(),
        "decide": 1.0,
        "issue": True,
    },
    {
        "name": "Synthetic package C: four-laning on the NH-753B centre line (seed 23)",
        "consultant": "Deccan Highway Engineers (synthetic)",
        "officer": "R. Iyer, Manager (Tech), PIU Amravati",
        "seed": 23,
        "fixed": set(),
        "decide": 0.6,
        "replies": True,
        "resubmit": {"S02", "S05", "S07", "S10", "S12", "S14", "S17", "S20", "S24", "S27", "S30", "S33"},
        "decide_r2": 0.25,
    },
    {
        "name": "Synthetic package D: four-laning on the NH-753B centre line (seed 42)",
        "consultant": "Vidarbha Road Consultancy (synthetic)",
        "officer": "S. Kulkarni, Project Director, PIU Akola",
        "seed": 42,
        "fixed": {f"S{n:02d}" for n in range(1, 66, 3)},
        "decide": 0.35,
    },
    {
        "name": "Synthetic package E: four-laning on the NH-753B centre line (seed 7, mostly corrected)",
        "consultant": "Satpura Design Associates (synthetic)",
        "officer": "",
        "seed": 7,
        "fixed": {f"S{n:02d}" for n in range(1, 66) if n % 4},
        "decide": 0.0,
    },
]

_REJECT_REMARKS = [
    "Clarified at the site visit: the figure in the drawing governs and is correct.",
    "Covered by the approved design basis report; no change needed.",
    "Item already provided under a different BOQ head; no duplication in the estimate.",
    "Not applicable to this stretch; the clause applies to hilly terrain only.",
]
_RANK = {"critical": 0, "major": 1, "minor": 2, "advisory": 3}


def _officer_pass(rid: str, officer: str, share: float) -> None:
    """Decide the most severe ``share`` of a review's findings as an officer would: accept most, refer some to
    the RO, reject a few with a remark."""
    r = store.review(rid)
    if not r or "result" not in r or share <= 0:
        return
    pending = [o for o in r["result"]["observations"] if o.get("status", "pending_review") == "pending_review"]
    pending.sort(key=lambda o: (_RANK.get(o["severity"], 9), o["id"]))
    take = pending[: round(len(pending) * share)]
    for i, o in enumerate(take):
        if o["severity"] != "critical" and i % 7 == 3:
            decide(rid, {"observation_ids": [o["id"]], "status": "rejected", "remark": _REJECT_REMARKS[i % len(_REJECT_REMARKS)], "officer": officer})
        elif o["severity"] in ("major", "minor") and i % 5 == 1:
            decide(rid, {"observation_ids": [o["id"]], "status": "referred", "remark": "Referred to the RO for a view on the design standard.", "officer": officer})
        else:
            decide(rid, {"observation_ids": [o["id"]], "status": "accepted", "remark": "", "officer": officer})


def _consultant_replies(first: str, second: str) -> None:
    """The consultant's returned register for the first submission: claims checked against the resubmission."""
    diff = compare(second, first)
    r = store.review(first) or {}
    replies: list[dict[str, Any]] = []
    for o in diff["resolved"]:
        replies.append({"observation_id": o["id"], "position": "complied", "reply": "Corrected in the resubmission."})
    for i, o in enumerate(diff["persisting"]):
        position, reply = [
            ("complied", "Complied; revised sheets enclosed."),
            ("partly_complied", "Partly complied; the rest will follow with the final DPR."),
            ("not_agreed", "Not agreed: the design follows the approved feasibility report."),
            ("clarified", "Clarification enclosed; the value is as per site survey."),
        ][i % 4]
        replies.append({"observation_id": o["id"], "position": position, "reply": reply})
    if replies:
        store.save_replies(r["project_id"], first, replies)
        for later in (first, second):
            _to_graph(_sync_review, later)


def _build_package(spec: dict[str, Any]) -> dict[str, Any]:
    p = store.create_project(
        spec["name"],
        {"nh_number": "753B", "lanes": 4, "terrain": "plain_rolling", "consultant": spec["consultant"]},
    )
    first = store.create_review(p["id"], "R1: first submission (synthetic, seeded errors)")
    generate(first["folder"], seed=spec["seed"], seeded=True, skip=set(spec["fixed"]))
    _start(first["id"], first["folder"], p["particulars"], wait=True)
    _officer_pass(first["id"], spec["officer"], spec["decide"])
    if spec.get("issue"):
        export(first["id"], "letter.docx", lang_code="en-IN", issue=True, officer=spec["officer"])
    if spec.get("resubmit"):
        fixed = set(spec["fixed"]) | spec["resubmit"]
        second = store.create_review(p["id"], f"R2: resubmission ({len(spec['resubmit'])} errors corrected)")
        generate(second["folder"], seed=spec["seed"], seeded=True, skip=fixed)
        _start(second["id"], second["folder"], p["particulars"], wait=True)
        if spec.get("replies"):
            _consultant_replies(first["id"], second["id"])
        _officer_pass(second["id"], spec["officer"], spec.get("decide_r2", 0))
    return store.project(p["id"])


_portfolio_lock = threading.Lock()


@app.post("/api/demo/portfolio")
def portfolio() -> dict[str, Any]:
    """Build the synthetic packages that are missing (by name), so it can run on every start."""
    with _portfolio_lock:
        have = {p["name"] for p in store.projects()}
        built = [_build_package(spec)["id"] for spec in PORTFOLIO if spec["name"] not in have]
        return {"built": built, "projects": len(store.projects())}


@app.get("/api/board")
def board() -> dict[str, Any]:
    """Every observation of each project's latest finished review, with the officer's decision, for triage
    across projects. Evidence and requirement text stay in the review; a card links to it."""
    projects: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []
    for p in store.projects():
        done = [r for r in p["reviews"] if r["status"] == "done"]
        if not done:
            continue
        latest = store.review(done[-1]["id"])
        if latest is None or "result" not in latest:
            continue
        projects.append({
            "id": p["id"],
            "name": p["name"],
            "consultant": p["particulars"].get("consultant"),
            "nh_number": p["particulars"].get("nh_number"),
            "review_id": latest["id"],
            "revision": latest["revision"],
            "label": latest["label"],
        })
        for o in latest["result"]["observations"]:
            cost = o.get("cost") or {}
            reply = o.get("reply") or {}
            cards.append({
                "id": o["id"],
                "project_id": p["id"],
                "review_id": latest["id"],
                "check_id": o["check_id"],
                "category": o["category"],
                "severity": o["severity"],
                "title": o["title"],
                "chainage": o.get("chainage"),
                "status": o.get("status", "pending_review"),
                "remark": o.get("remark", ""),
                "officer": o.get("officer", ""),
                "decided_at": o.get("decided_at"),
                "cost_low": cost.get("low"),
                "cost_high": cost.get("high"),
                "reply_position": reply.get("position"),
            })
    return {"projects": projects, "cards": cards}


@app.get("/api/reviews/{rid}")
def review(rid: str) -> dict[str, Any]:
    return _review_or_404(rid)


@app.get("/api/reviews/{rid}/status")
def review_status(rid: str) -> dict[str, Any]:
    return _review_or_404(rid, with_result=False)


@app.post("/api/reviews/{rid}/decisions")
def decide(rid: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    r = _review_or_404(rid, with_result=False)
    status = str(payload.get("status", ""))
    remark = str(payload.get("remark", "")).strip()
    if status == "rejected" and not remark:
        raise HTTPException(422, "A remark is required to reject an observation")
    ids = payload.get("observation_ids") or [payload.get("observation_id")]
    out = []
    for oid in ids:
        if not oid:
            continue
        try:
            out.append(store.decide(r["project_id"], str(oid), status, remark, str(payload.get("officer", "")).strip() or "Reviewing officer"))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
    for d in out:
        _to_graph(graph.set_status, r["project_id"], d["observation_id"], d["status"])
    if hooks.configured() and out:
        head = store.verify_log(r["project_id"])["head"]
        for d in out:
            hooks.emit("decision.recorded", {"project": {"id": r["project_id"]}, "review": {"id": rid, "revision": r["revision"]},
                                             **d, "log_head": head})
    return {"decisions": out}


@app.get("/api/reviews/{rid}/compare/{other}")
def compare(rid: str, other: str) -> dict[str, Any]:
    """What changed from the earlier review ``other`` to ``rid``."""
    new, old = _review_or_404(rid), _review_or_404(other)
    if "result" not in new or "result" not in old:
        raise HTTPException(409, "Both reviews must be complete")
    a = {o["id"]: o for o in old["result"]["observations"]}
    b = {o["id"]: o for o in new["result"]["observations"]}

    def brief(o: dict[str, Any]) -> dict[str, Any]:
        return {k: o.get(k) for k in ("id", "check_id", "severity", "title", "chainage", "status", "category")}

    gone = [o for i, o in a.items() if i not in b]
    added = [o for i, o in b.items() if i not in a]
    # The same finding with different figures (a count of 2 corrected to 3 that is still
    # wrong) has a new fingerprint. Pair it with the earlier one by check and subject, so it
    # shows as still open with changed figures rather than as one resolved and one new.
    changed: list[dict[str, Any]] = []
    for o in list(added):
        subject = (o.get("subject") or "").strip()
        if not subject:
            continue
        twin = next((g for g in gone if g["check_id"] == o["check_id"] and (g.get("subject") or "").strip() == subject), None)
        if twin is None:
            continue
        gone.remove(twin)
        added.remove(o)
        changed.append({**brief(o), "was": twin["title"], "was_id": twin["id"]})
    return {
        "from": {"id": old["id"], "label": old["label"], "revision": old["revision"]},
        "to": {"id": new["id"], "label": new["label"], "revision": new["revision"]},
        "resolved": [brief(o) for o in gone],
        "persisting": [brief(o) for i, o in b.items() if i in a],
        "changed": changed,
        "new": [brief(o) for o in added],
    }


@app.post("/api/reviews/{rid}/replies")
async def upload_replies(rid: str, file: UploadFile = File(...)) -> dict[str, Any]:
    """The consultant's returned register: replies and positions to the observations of this review."""
    r = _review_or_404(rid)
    if "result" not in r:
        raise HTTPException(409, "Review is not complete")
    if not (file.filename or "").lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(422, "Upload the observation register as an Excel workbook (.xlsx)")
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
    try:
        found = replying.read_replies(tmp.name)
    except replying.ReplyError as exc:
        raise HTTPException(422, str(exc))
    finally:
        os.unlink(tmp.name)
    known = {o["id"] for o in r["result"]["observations"]}
    kept = [x for x in found if x["observation_id"] in known]
    if not kept:
        raise HTTPException(422, "No reply in the file matches an observation of this review. Use the register exported from it.")
    store.save_replies(r["project_id"], rid, kept)
    for later in store.reviews(r["project_id"]):
        if later["status"] == "done" and later["revision"] >= r["revision"]:
            _to_graph(_sync_review, later["id"])
    by: dict[str, int] = {}
    for x in kept:
        by[x["position"]] = by.get(x["position"], 0) + 1
    return {"imported": len(kept), "unknown": len(found) - len(kept), "by_position": by}


@app.get("/api/reviews/{rid}/compliance/{earlier}")
def compliance(rid: str, earlier: str) -> dict[str, Any]:
    """Whether the replies to the earlier review are borne out by this one."""
    new, old = _review_or_404(rid), _review_or_404(earlier)
    if "result" not in new or "result" not in old:
        raise HTTPException(409, "Both reviews must be complete")
    if new["project_id"] != old["project_id"] or old["revision"] >= new["revision"]:
        raise HTTPException(422, "Compare a review with an earlier review of the same project")
    out = replying.compliance(old["result"], new["result"], store.replies(earlier))
    return {"from": {"id": old["id"], "revision": old["revision"], "label": old["label"]},
            "to": {"id": new["id"], "revision": new["revision"], "label": new["label"]}, **out}


@app.get("/api/reviews/{rid}/pages/{doc_id}/{page}.png")
def page_image(rid: str, doc_id: str, page: int) -> Response:
    r = _review_or_404(rid)
    if "result" not in r:
        raise HTTPException(409, "Review is not complete")
    doc = next((d for d in r["result"]["documents"] if d["id"] == doc_id), None)
    if doc is None or doc["format"] != "pdf" or not (1 <= page <= doc["pages"]):
        raise HTTPException(404, "Page not found")
    cache = os.path.join(r["folder"], ".pages")
    os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, f"{doc_id}-{page}.png")
    if not os.path.exists(out):
        import pypdfium2

        folder = os.path.abspath(r["folder"])
        source = os.path.abspath(os.path.join(folder, doc.get("path") or doc["name"]))
        if os.path.commonpath([folder, source]) != folder or not os.path.isfile(source):
            raise HTTPException(404, "Page not found")
        # pdfium draws drawing volumes of several hundred megabytes, and files that pdfminer cannot parse.
        pdf = pypdfium2.PdfDocument(source)
        try:
            pdf[page - 1].render(scale=110 / 72).to_pil().save(out, format="PNG")
        except Exception:
            raise HTTPException(404, "Page could not be drawn")
        finally:
            pdf.close()
    return FileResponse(out, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/reviews/{rid}/export/{kind}")
def export(rid: str, kind: str, lang_code: str = Query("en-IN", alias="lang"), issue: bool = False,
           officer: str = Query("", max_length=120)) -> Response:
    r = _review_or_404(rid)
    if "result" not in r:
        raise HTTPException(409, "Review is not complete")
    result = r["result"]
    # The letter and the register name the project. A real upload has no project.json beside
    # it, so take the name and highway the officer entered when the review has none.
    owner = store.project(r["project_id"]) or {}
    stated = dict(result.get("project") or {})
    stated["name"] = stated.get("name") or owner.get("name") or ""
    stated["nh_number"] = normal_nh(stated.get("nh_number") or owner.get("particulars", {}).get("nh_number") or "")
    result = {**result, "project": stated}
    stem = f"DPR-review-R{r['revision']}"
    translations = None
    if kind == "letter.docx" and lang_code != "en-IN":
        _language_or_422(lang_code)
        kept = [o for o in result["observations"] if o.get("status") != "rejected"]
        translations = _language_call(lang.translate_result, {"observations": kept}, lang_code, store)
        stem += f"-{lang_code.split('-')[0]}"
    if kind == "result.json":
        return JSONResponse(result, headers={"Content-Disposition": f'attachment; filename="{stem}.json"'})
    if kind == "findings.kml":
        text, _ = findings_kml(result, stated["name"])
        return Response(text, media_type="application/vnd.google-earth.kml+xml",
                        headers={"Content-Disposition": f'attachment; filename="{stem}-observations.kml"'})
    with tempfile.TemporaryDirectory() as tmp:
        if kind == "register.xlsx":
            path = os.path.join(tmp, "register.xlsx")
            write_register(result, path, store.verify_log(r["project_id"]))
            media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            name = f"{stem}-observation-register.xlsx"
        elif kind == "note.docx":
            path = os.path.join(tmp, "note.docx")
            write_approval_note(r, path, lang_code)
            media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            name = f"{stem}-note-for-approval{'-' + lang_code.split('-')[0] if lang_code != 'en-IN' else ''}.docx"
        elif kind == "site-visit.docx":
            path = os.path.join(tmp, "site.docx")
            translate = None
            if lang_code != "en-IN":
                _language_or_422(lang_code)

                def translate(text: str, _code: str = lang_code) -> str | None:
                    out = _language_call(lang.translate, text, _code, store)
                    return out["text"] if out["accepted"] else None

            write_site_sheet(result, store.project(r["project_id"]), path, translate, lang.LANGUAGES.get(lang_code))
            media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            name = f"{stem}-site-verification{'-' + lang_code.split('-')[0] if lang_code != 'en-IN' else ''}.docx"
        elif kind == "letter.docx":
            path = os.path.join(tmp, "letter.docx")
            formal = None
            if issue:
                pid = r["project_id"]
                particulars = owner.get("particulars", {})
                number = f"DPR/{normal_nh(stated['nh_number']) or pid}/R{r['revision']}/{len(store.issued(pid)) + 1:02d}"
                formal = {"number": number, "date": review_day(store_now()), "revision": r["revision"],
                          "addressee": ("The DPR Consultant\n" + str(particulars["consultant"])) if particulars.get("consultant") else None,
                          "officer": officer.strip(), "signatory": "Project Director", "log_head": store.verify_log(pid).get("head")}
            write_letter(result, path, translations=translations, language=lang.LANGUAGES.get(lang_code), formal=formal)
            media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            name = f"{stem}-observation-letter.docx"
        else:
            raise HTTPException(404, "Unknown export")
        with open(path, "rb") as fh:
            data = fh.read()
    if kind == "letter.docx" and issue:
        record = store.record_issue(r["project_id"], r["revision"], formal["number"], hashlib.sha256(data).hexdigest(), officer.strip())
        name = f"{stem}-letter-{record['number'].rsplit('/', 1)[-1]}.docx"
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def write_approval_note(r: dict[str, Any], path: str, lang_code: str) -> None:
    """The note for approval of review ``r``, compared with the submission before it when there is one."""
    project = store.project(r["project_id"])
    earlier = [x for x in project["reviews"] if x["status"] == "done" and x["revision"] < r["revision"]]
    change = claims = None
    if earlier:
        old = store.review(earlier[-1]["id"])
        change = compare(r["id"], old["id"])
        claims = replying.compliance(old["result"], r["result"], store.replies(old["id"]))
    parts = note_paragraphs(r["result"], r, project, change, claims)
    translate = None
    if lang_code != "en-IN":
        _language_or_422(lang_code)
        texts = list(dict.fromkeys(t for k, t in parts if k != "note"))
        done = _language_call(lang.translate_result, {"observations": [{"id": str(i), "title": t, "detail": t, "action": ""} for i, t in enumerate(texts)]}, lang_code, store)
        table = {t: done[str(i)]["fields"]["title"] for i, t in enumerate(texts) if "title" not in done[str(i)]["rejected"]}
        translate = table.get
    write_note(parts, path, translate, lang.LANGUAGES.get(lang_code))


@app.post("/api/reviews/{rid}/observations/{oid}/wording")
def wording(rid: str, oid: str) -> dict[str, Any]:
    r = _review_or_404(rid)
    obs = next((o for o in r.get("result", {}).get("observations", []) if o["id"] == oid), None)
    if obs is None:
        raise HTTPException(404, "Observation not found")
    return llm.reword(obs)


@app.put("/api/reviews/{rid}/observations/{oid}/wording")
def keep_wording(rid: str, oid: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Keep wording for the letter (the letter then uses it in place of the title); empty text removes it."""
    r = _review_or_404(rid)
    if not any(o["id"] == oid for o in r.get("result", {}).get("observations", [])):
        raise HTTPException(404, "Observation not found")
    text = str(payload.get("text") or "").strip()[:2000]
    store.save_wording(r["project_id"], oid, text)
    return {"observation_id": oid, "wording": text or None}


def _graph_call(fn, *args: Any) -> Any:
    if not graph.configured():
        raise HTTPException(503, "The review graph is off (set NEO4J_URI).")
    try:
        return fn(*args)
    except graph.GraphError as exc:
        raise HTTPException(503, str(exc))


@app.get("/api/graph/status")
def graph_status() -> dict[str, Any]:
    return {**graph.status(), **_graph_state}


@app.post("/api/graph/sync")
def graph_sync() -> dict[str, Any]:
    """Rebuild the graph from the store: every complete review of every project."""
    if not graph.configured():
        raise HTTPException(503, "The review graph is off (set NEO4J_URI).")
    synced = 0
    for p in store.projects():
        for r in p["reviews"]:
            if r["status"] == "done":
                _graph_call(_sync_review, r["id"])
                synced += 1
    _graph_state.update(last_error=None, last_sync=store_now())
    return {"reviews": synced, **graph.status()}


@app.get("/api/graph/insights")
def graph_insights(project: str | None = None) -> dict[str, Any]:
    return _graph_call(graph.insights, 12, project)


@app.get("/api/reviews/{rid}/graph")
def review_graph(rid: str) -> dict[str, Any]:
    _review_or_404(rid, with_result=False)
    return {**_graph_call(graph.review_overview, rid), "network": _graph_call(graph.review_network, rid)}


@app.get("/api/reviews/{rid}/structures/{entity_id}")
def structure_trace(rid: str, entity_id: str) -> dict[str, Any]:
    _review_or_404(rid, with_result=False)
    trace = _graph_call(graph.structure_trace, rid, entity_id)
    if trace is None:
        raise HTTPException(404, "Structure not found in the graph")
    return trace


@app.get("/api/ask/suggestions")
def ask_suggestions(review: str | None = None) -> dict[str, Any]:
    return {
        "enabled": graph.configured(),
        "free_questions": graph.configured() and llm.configured(),
        "suggestions": asking.suggestions(review),
    }


@app.post("/api/ask")
def ask(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """A question about the review graph: a suggested one, or a free one turned into a read-only query."""
    review_id = payload.get("review") or None
    if review_id:
        _review_or_404(str(review_id), with_result=False)
    code = str(payload.get("lang") or "en-IN")
    if code not in lang.LANGUAGES:
        raise HTTPException(422, f"Unsupported language: {code}")
    try:
        return _graph_call(
            asking.ask, str(payload.get("question") or ""), review_id, payload.get("suggestion") or None, code
        )
    except asking.AskError as exc:
        raise HTTPException(422, str(exc))


@app.get("/api/feedback")
def feedback() -> dict[str, Any]:
    """Officer decisions per check: what the officers accept and reject, and why."""
    return store.check_feedback()


@app.get("/api/rules")
def rules() -> dict[str, Any]:
    pack = load_rules()
    for rule in pack["rules"]:
        rule["in_force_from"] = in_force_from(rule)
        rule["in_force_to"] = in_force_to(rule)
    return {"rules": pack, "completeness": load_pack("completeness_nh_dpr.yaml")}


# ---- proof: the check catalogue and the seeded-error benchmark ----

_proof: dict[str, Any] = {"status": "idle", "data": None, "error": None}
_proof_lock = threading.Lock()


def _proof_path() -> str:
    return os.path.join(DATA_DIR, f"proof-{proof.fingerprint()}.json")


def _build_proof() -> None:
    try:
        data = proof.build()
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(_proof_path(), "w") as fh:
            json.dump(data, fh)
        _proof.update(status="done", data=data, error=None)
    except Exception as exc:  # reported on the page; the next request tries again
        _proof.update(status="failed", error=f"{type(exc).__name__}: {exc}"[:300])


def _start_proof() -> None:
    with _proof_lock:
        if _proof["status"] in ("running", "done"):
            return
        path = _proof_path()
        if os.path.exists(path):
            with open(path) as fh:
                _proof.update(status="done", data=json.load(fh), error=None)
            return
        _proof.update(status="running", error=None)
    threading.Thread(target=_build_proof, daemon=True).start()


@app.get("/api/proof")
def proof_view() -> JSONResponse:
    """Every check with its clause and its benchmark score. The first call starts the run (202 until it is done)."""
    _start_proof()
    if _proof["status"] == "done":
        return JSONResponse({"status": "done", **_proof["data"]})
    code = 500 if _proof["status"] == "failed" else 202
    return JSONResponse({"status": _proof["status"], "error": _proof["error"]}, status_code=code)


@app.on_event("startup")
def prepare() -> None:
    """On a fresh server: load the demo project if asked to, and fill an empty graph from the store."""

    def work() -> None:
        if os.environ.get("DHARATAL_DEMO_ON_START") == "1" and not store.projects():
            demo()
        if os.environ.get("DHARATAL_PORTFOLIO") == "1":
            try:
                portfolio()
            except Exception as exc:  # the site still serves; the log says why the packages are missing
                print(f"Portfolio not built: {type(exc).__name__}: {exc}", flush=True)
        if graph.configured():
            try:
                if graph.status().get("reviews") == 0 and any(r["status"] == "done" for p in store.projects() for r in p["reviews"]):
                    graph_sync()
            except Exception as exc:
                _graph_state["last_error"] = f"{type(exc).__name__}: {exc}"[:300]
        if os.environ.get("DHARATAL_PROOF_ON_START") == "1":
            _start_proof()

    threading.Thread(target=work, daemon=True).start()


if os.path.isdir(WEB_DIR):
    app.mount("/assets", StaticFiles(directory=os.path.join(WEB_DIR, "assets")), name="assets")

    @app.get("/{path:path}")
    def spa(path: str) -> Response:
        # An unknown API address is an error, not the workbench page: a client expecting JSON would get HTML.
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        target = os.path.normpath(os.path.join(WEB_DIR, path))
        if path and target.startswith(os.path.abspath(WEB_DIR)) and os.path.isfile(target):
            return FileResponse(target)
        # Every other address is a page of the workbench; the browser router draws it. The page is not cached,
        # so after a deploy the browser asks for the new bundle instead of an old one that is gone.
        return FileResponse(os.path.join(WEB_DIR, "index.html"), headers={"Cache-Control": "no-cache"})
