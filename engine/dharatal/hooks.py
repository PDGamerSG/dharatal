"""Events for other systems: a signed webhook when a review completes or an officer decides.

An authority's systems (a document management system, a project monitoring
portal, a data lake) can follow the reviews without polling. With
``DHARATAL_WEBHOOK_URL`` set, each event is POSTed as JSON. With
``DHARATAL_WEBHOOK_SECRET`` set, the body is signed: the header
``X-Dharatal-Signature`` carries ``sha256=<HMAC-SHA256 of the body>``, so the
receiver can check that the event came from this server and was not changed.
A failed delivery is retried three times, then recorded; it never affects the
review.

Events:
- ``review.completed``: project, review, summary, coverage, and links to the review and its exports;
- ``review.failed``: project, review and the message;
- ``decision.recorded``: project, review, observation, decision, remark and officer, and the decision log's chain head.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

_state: dict[str, Any] = {"delivered": 0, "failed": 0, "last_error": None, "last_event": None}


def configured() -> bool:
    return bool(os.environ.get("DHARATAL_WEBHOOK_URL"))


def status() -> dict[str, Any]:
    return {"configured": configured(), "signed": bool(os.environ.get("DHARATAL_WEBHOOK_SECRET")), **_state}


def sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _deliver(event: str, body: bytes, headers: dict[str, str]) -> None:
    import httpx

    url = os.environ["DHARATAL_WEBHOOK_URL"]
    error = None
    for attempt in range(4):
        try:
            r = httpx.post(url, content=body, headers=headers, timeout=10.0)
            if r.status_code < 300:
                _state["delivered"] += 1
                _state["last_event"] = event
                return
            error = f"HTTP {r.status_code}"
        except httpx.HTTPError as exc:
            error = type(exc).__name__
        time.sleep(min(8.0, 0.5 * 2 ** attempt))
    _state["failed"] += 1
    _state["last_error"] = f"{event}: {error}"


def emit(event: str, data: dict[str, Any], wait: bool = False) -> str | None:
    """Send an event if a webhook is configured. Returns the event id."""
    if not configured():
        return None
    eid = uuid.uuid4().hex
    payload = {"id": eid, "event": event, "sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "data": data}
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    headers = {"Content-Type": "application/json", "X-Dharatal-Event": event, "X-Dharatal-Delivery": eid}
    secret = os.environ.get("DHARATAL_WEBHOOK_SECRET")
    if secret:
        headers["X-Dharatal-Signature"] = sign(body, secret)
    if wait:
        _deliver(event, body, headers)
    else:
        threading.Thread(target=_deliver, args=(event, body, headers), daemon=True).start()
    return eid


def tokens() -> set[str]:
    return {t.strip() for t in os.environ.get("DHARATAL_API_TOKENS", "").split(",") if len(t.strip()) >= 16}
