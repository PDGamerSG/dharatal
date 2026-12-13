"""Indian-language layer on Sarvam AI: translation, read-out and dictation.

A DPR review is written in English, but the people who act on it are not all
English readers: the Official Languages Act asks for Hindi alongside English in
the Authority's correspondence, and site engineers and regional officers work
in the language of their state. This module puts an observation into those
languages without letting a model change what the observation says.

- ``translate`` sends text to Sarvam's translation API (``mayura:v1``, formal
  mode, international numerals). The translation is accepted only when it holds
  exactly the numbers of the English text, none missing and none added. A
  rejected field keeps its English text.
- ``speak`` reads text aloud (``bulbul``) for an officer on site.
- ``transcribe`` turns a dictated remark into text (``saaras``).

The layer is off unless ``SARVAM_API_KEY`` is set. ``DHARATAL_SARVAM_URL``
points it at another host (a proxy inside the Authority's network, or a stub in
tests). No check depends on it.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import unicodedata
from typing import Any, Protocol

# Languages that mayura:v1 translates with all options (10 Indian languages and English).
LANGUAGES: dict[str, str] = {
    "en-IN": "English",
    "hi-IN": "हिन्दी",
    "bn-IN": "বাংলা",
    "gu-IN": "ગુજરાતી",
    "kn-IN": "ಕನ್ನಡ",
    "ml-IN": "മലയാളം",
    "mr-IN": "मराठी",
    "od-IN": "ଓଡ଼ିଆ",
    "pa-IN": "ਪੰਜਾਬੀ",
    "ta-IN": "தமிழ்",
    "te-IN": "తెలుగు",
}
CHUNK = 900  # mayura:v1 takes at most 1,000 characters per request
TTS_LIMIT = 2500
FIELDS = ("title", "detail", "action")

_NUM = re.compile(r"\d+(?:[.,]\d+)*")


class Cache(Protocol):
    def get_translation(self, key: str) -> str | None: ...
    def put_translation(self, key: str, lang: str, source: str, text: str) -> None: ...


class LanguageError(RuntimeError):
    """The language service is off, refused the request, or did not answer."""


def configured() -> bool:
    return bool(os.environ.get("SARVAM_API_KEY"))


def status() -> dict[str, Any]:
    return {
        "enabled": configured(),
        "provider": "Sarvam AI" if configured() else None,
        "languages": [{"code": k, "name": v} for k, v in LANGUAGES.items()],
    }


def _base() -> str:
    return os.environ.get("DHARATAL_SARVAM_URL", "https://api.sarvam.ai").rstrip("/")


def _headers() -> dict[str, str]:
    return {"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")}


def _post(path: str, timeout: float = 60.0, **kwargs: Any) -> dict[str, Any]:
    if not configured():
        raise LanguageError("No language service is configured (set SARVAM_API_KEY).")
    import httpx

    try:
        response = httpx.post(_base() + path, headers=_headers(), timeout=timeout, **kwargs)
    except httpx.HTTPError as exc:
        raise LanguageError(f"The language service did not answer ({type(exc).__name__}).") from exc
    if response.status_code >= 400:
        detail = ""
        try:
            body = response.json()
            detail = str((body.get("error") or {}).get("message") or body.get("detail") or "")[:200]
        except Exception:
            pass
        raise LanguageError(f"The language service refused the request ({response.status_code}){': ' + detail if detail else ''}.")
    return response.json()


# ---- number guard ----

def _ascii_digits(text: str) -> str:
    """Devanagari, Bengali, Tamil and other digits to 0-9, so that the guard compares like with like."""
    out = []
    for ch in text:
        if ch.isdigit() and not ("0" <= ch <= "9"):
            try:
                out.append(str(unicodedata.digit(ch)))
                continue
            except (TypeError, ValueError):
                pass
        out.append(ch)
    return "".join(out)


def numbers(text: str) -> list[str]:
    found = []
    for m in _NUM.findall(_ascii_digits(text)):
        n = m.replace(",", "").rstrip(".")
        if "." in n:
            n = n.rstrip("0").rstrip(".")
        found.append(n)
    return sorted(found)


def same_numbers(source: str, translated: str) -> tuple[bool, str]:
    a, b = numbers(source), numbers(translated)
    if a == b:
        return True, "Every number of the English text is in the translation, and no other."
    missing = sorted(set(a) - set(b))
    extra = sorted(set(b) - set(a))
    parts = []
    if missing:
        parts.append("missing " + ", ".join(missing[:6]))
    if extra:
        parts.append("added " + ", ".join(extra[:6]))
    if not parts:
        parts.append("a number appears a different number of times")
    return False, "Translation rejected: " + "; ".join(parts) + "."


# ---- translation ----

_CHAINAGE = re.compile(r"\d+\+\d{3}")
_SPACED_CHAINAGE = re.compile(r"(\d)\s+\+\s*(\d{3})(?!\d)|(\d)\s*\+\s+(\d{3})(?!\d)")


def tidy(source: str, translated: str) -> str:
    """Put back a chainage the service spaced out ("10 + 760" for "10+760"), when the English had chainages."""
    if not _CHAINAGE.search(source):
        return translated
    return _SPACED_CHAINAGE.sub(lambda m: f"{m.group(1) or m.group(3)}+{m.group(2) or m.group(4)}", translated)


def _chunks(text: str, size: int = CHUNK) -> list[str]:
    if len(text) <= size:
        return [text]
    out, current = [], ""
    for sentence in re.split(r"(?<=[.;:!?])\s+", text):
        while len(sentence) > size:  # a single very long sentence: split on spaces
            cut = sentence.rfind(" ", 0, size) if " " in sentence[:size] else size
            out.append((current + " " + sentence[:cut]).strip() if current else sentence[:cut])
            current, sentence = "", sentence[cut:].lstrip()
        if len(current) + len(sentence) + 1 > size:
            out.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        out.append(current)
    return out


def cache_key(text: str, lang: str) -> str:
    return hashlib.sha256(f"mayura:v1|formal|{lang}|{text}".encode()).hexdigest()[:32]


# Tried in order. On the live service mayura:v1 sometimes drops a decimal ("below 5.5 m" became "below 5 m" in
# Bengali and Marathi) or repeats itself (Tamil); the number guard catches that, and the next model is tried.
MODELS = ["mayura:v1", "sarvam-translate:v1"]


def _translate_raw(text: str, lang: str, model: str = "mayura:v1") -> str:
    pieces = []
    for chunk in _chunks(text, CHUNK if model == "mayura:v1" else 1800):
        request: dict[str, Any] = {
            "input": chunk,
            "source_language_code": "en-IN",
            "target_language_code": lang,
            "model": model,
            "mode": "formal",
        }
        if model == "mayura:v1":
            request["numerals_format"] = "international"
        body = _post("/translate", json=request)
        pieces.append(str(body.get("translated_text", "")).strip())
    return " ".join(p for p in pieces if p)


def translate(text: str, lang: str, cache: Cache | None = None) -> dict[str, Any]:
    """Translate English ``text`` into ``lang``. The result is accepted only if the numbers survive."""
    if lang not in LANGUAGES:
        raise LanguageError(f"Unsupported language: {lang}")
    if lang == "en-IN" or not text.strip():
        return {"text": text, "accepted": True, "reason": "No translation needed."}
    key = cache_key(text, lang)
    translated = cache.get_translation(key) if cache else None
    if translated is not None:
        return {"text": tidy(text, translated), "accepted": True, "reason": "From the cache of accepted translations.", "cached": True}
    first: tuple[str, str] | None = None
    for model in MODELS:
        out = tidy(text, _translate_raw(text, lang, model))
        ok, reason = same_numbers(text, out)
        if ok:
            if cache:
                cache.put_translation(key, lang, text, out)
            return {"text": out, "accepted": True, "reason": reason, "model": model, "cached": False}
        first = first or (out, reason)
    out, reason = first
    return {"text": text, "accepted": False, "reason": reason, "rejected_text": out, "cached": False}


def translate_observation(observation: dict[str, Any], lang: str, cache: Cache | None = None) -> dict[str, Any]:
    """Title, detail and action of one observation in ``lang``; a field that fails the guard stays in English."""
    fields: dict[str, str] = {}
    rejected: dict[str, str] = {}
    rejected_text: dict[str, str] = {}
    for name in FIELDS:
        source = observation.get(name) or ""
        if name == "detail" and source == observation.get("title"):
            continue  # many observations repeat the title as the detail
        out = translate(source, lang, cache)
        fields[name] = out["text"]
        if not out["accepted"]:
            rejected[name] = out["reason"]
            rejected_text[name] = out.get("rejected_text") or ""
    if "detail" not in fields:
        fields["detail"] = fields["title"]
    return {
        "observation_id": observation["id"],
        "lang": lang,
        "language": LANGUAGES[lang],
        "fields": fields,
        "accepted": not rejected,
        "rejected": rejected,
        # What the service returned for a rejected field, for diagnosis. The workbench does not show it.
        "rejected_text": rejected_text,
        "note": "Machine translation, checked for numbers. The English text governs.",
    }


def translate_result(result: dict[str, Any], lang: str, cache: Cache | None = None, workers: int = 6) -> dict[str, dict[str, Any]]:
    """Every observation of a review in ``lang``, keyed by observation id. Requests run a few at a time."""
    from concurrent.futures import ThreadPoolExecutor

    observations = result.get("observations", [])
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        done = list(pool.map(lambda o: translate_observation(o, lang, cache), observations))
    return {t["observation_id"]: t for t in done}


# ---- speech ----

def speak(text: str, lang: str) -> bytes:
    """WAV audio of ``text`` read in ``lang``."""
    if lang not in LANGUAGES:
        raise LanguageError(f"Unsupported language: {lang}")
    text = text.strip()[:TTS_LIMIT]
    if not text:
        raise LanguageError("Nothing to read.")
    body = _post(
        "/text-to-speech",
        json={
            "text": text,
            "language_code": lang,
            "model": os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3"),
            "speaker": os.environ.get("SARVAM_TTS_SPEAKER", "shubh"),
            "pace": 0.95,
        },
    )
    audios = body.get("audios") or []
    if not audios:
        raise LanguageError("The language service returned no audio.")
    return base64.b64decode("".join(audios))


def transcribe(audio: bytes, filename: str, lang: str = "unknown", translate_to_english: bool = False) -> dict[str, Any]:
    """Text of a short dictated remark (up to 30 seconds)."""
    if lang != "unknown" and lang not in LANGUAGES:
        raise LanguageError(f"Unsupported language: {lang}")
    if not audio:
        raise LanguageError("The recording is empty.")
    body = _post(
        "/speech-to-text",
        data={"model": "saaras:v4", "language_code": lang, "mode": "translate" if translate_to_english else "transcribe"},
        files={"file": (filename or "remark.webm", audio)},
        timeout=90.0,
    )
    return {"transcript": str(body.get("transcript", "")).strip(), "language": body.get("language_code") or lang}
