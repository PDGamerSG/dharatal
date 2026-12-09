"""Optional language-model layer. It rewords a finding; it never creates or changes one.

The model is given one observation that the checks already produced, with its
evidence. It returns formal wording for the observation letter. The wording is
accepted only if every number in it is already present in the observation.
Anything else is discarded and the deterministic text is kept.

The layer is off unless these are set:
    DHARATAL_LLM_URL    base URL of an OpenAI-compatible chat-completions API
    DHARATAL_LLM_KEY    API key
    DHARATAL_LLM_MODEL  model name
A model served inside the Authority's network can be used the same way, so
that no project data leaves it.

When those are not set and ``SARVAM_API_KEY`` is, the layer uses Sarvam's
OpenAI-compatible chat API (``sarvam-105b``, model chosen by
``DHARATAL_SARVAM_CHAT_MODEL``) with the same number guard.
"""

from __future__ import annotations

import os
import re
from typing import Any

_NUM = re.compile(r"\d+(?:[.,]\d+)*")

SYSTEM = (
    "You draft review observations for highway Detailed Project Reports. "
    "Rewrite the finding you are given as one formal paragraph for an observation letter to the DPR consultant. "
    "Use only the facts given. Do not add any number, chainage, clause, document name or cause that is not in the finding. "
    "Do not state that anything is certain: the finding is machine-generated and an officer will review it. "
    "Plain English, at most 90 words, no lists, no headings."
)


def _endpoint() -> tuple[str, str, str, dict[str, Any]] | None:
    """(base URL, key, model, extra request fields) of the configured model, or None."""
    if all(os.environ.get(k) for k in ("DHARATAL_LLM_URL", "DHARATAL_LLM_KEY", "DHARATAL_LLM_MODEL")):
        return os.environ["DHARATAL_LLM_URL"], os.environ["DHARATAL_LLM_KEY"], os.environ["DHARATAL_LLM_MODEL"], {}
    if os.environ.get("SARVAM_API_KEY"):
        base = os.environ.get("DHARATAL_SARVAM_URL", "https://api.sarvam.ai").rstrip("/") + "/v1"
        model = os.environ.get("DHARATAL_SARVAM_CHAT_MODEL", "sarvam-105b")
        # sarvam-105b thinks before it answers unless told not to; the wording needs no reasoning.
        return base, os.environ["SARVAM_API_KEY"], model, {"reasoning_effort": None}
    return None


def configured() -> bool:
    return _endpoint() is not None


def provider() -> str | None:
    end = _endpoint()
    if end is None:
        return None
    return "Sarvam AI" if "SARVAM_API_KEY" in os.environ and not os.environ.get("DHARATAL_LLM_URL") else end[2]


def _numbers(text: str) -> set[str]:
    out = set()
    for m in _NUM.findall(text):
        n = m.replace(",", "").rstrip(".")
        out.add(n)
        if "." in n:
            out.add(n.rstrip("0").rstrip("."))
    return out


def facts(observation: dict[str, Any]) -> str:
    lines = [
        f"Finding: {observation['title']}",
        f"Detail: {observation['detail']}",
        f"Severity: {observation['severity']}",
        f"Requirement: {observation['requirement']['ref']}. {observation['requirement']['text']}",
        f"Suggested action: {observation['action']}",
    ]
    for e in observation["evidence"]:
        where = ", ".join(str(x) for x in (e.get("doc_name"), f"page {e['page']}" if e.get("page") else None, e.get("caption")) if x)
        lines.append(f"Evidence: {e['label']}: {e['value']} ({where})")
    return "\n".join(lines)


def verify(wording: str, observation: dict[str, Any]) -> tuple[bool, str]:
    """True when the wording brings in no number of its own."""
    allowed = _numbers(facts(observation))
    extra = sorted(n for n in _numbers(wording) if n not in allowed)
    if extra:
        return False, f"Wording rejected: it contains number(s) not in the finding: {', '.join(extra[:6])}."
    if len(wording.split()) > 140:
        return False, "Wording rejected: too long."
    return True, "Wording accepted: every number is present in the finding."


def reword(observation: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
    end = _endpoint()
    if end is None:
        return {"accepted": False, "wording": None, "reason": "No language model is configured."}
    import httpx

    base, key, model, extra = end
    try:
        response = httpx.post(
            base.rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": facts(observation)},
                ],
                **extra,
            },
            timeout=timeout,
        )
        response.raise_for_status()
        wording = response.json()["choices"][0]["message"]["content"] or ""
        # A reasoning model may still wrap its thinking in tags; keep only the answer.
        wording = re.sub(r"<think>.*?</think>", "", wording, flags=re.S).strip()
    except Exception as exc:
        return {"accepted": False, "wording": None, "reason": f"Language model call failed: {type(exc).__name__}."}
    ok, reason = verify(wording, observation)
    return {"accepted": ok, "wording": wording if ok else None, "rejected_text": None if ok else wording, "reason": reason}
