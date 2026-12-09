"""The consultant's replies to an observation register, and whether the next submission bears them out.

The register (``register.xlsx``) has a column for the consultant's reply and one
for the position taken: Complied, Partly complied, Not agreed or Clarified. The
consultant returns the register with the resubmission. ``read_replies`` takes
the replies back by observation id. ``compliance`` then compares each claim with
the review of the resubmission: an observation the consultant says is complied
with, but that the checks find again, is a claim not borne out.
"""

from __future__ import annotations

import re
from typing import Any

POSITIONS = {
    "complied": "complied",
    "compiled": "complied",
    "done": "complied",
    "corrected": "complied",
    "incorporated": "complied",
    "partly complied": "partly_complied",
    "partially complied": "partly_complied",
    "part complied": "partly_complied",
    "not agreed": "not_agreed",
    "disagreed": "not_agreed",
    "not accepted": "not_agreed",
    "clarified": "clarified",
    "noted": "clarified",
    "clarification": "clarified",
}
LABEL = {"complied": "Complied", "partly_complied": "Partly complied", "not_agreed": "Not agreed", "clarified": "Clarified"}
_ID = re.compile(r"^[0-9a-f]{12}$")


class ReplyError(ValueError):
    """The file is not a register with replies."""


def position(text: str) -> str | None:
    t = re.sub(r"\s+", " ", str(text or "").strip().lower())
    if not t:
        return None
    if t in POSITIONS:
        return POSITIONS[t]
    for key, value in sorted(POSITIONS.items(), key=lambda kv: -len(kv[0])):
        if t.startswith(key):
            return value
    return None


def read_replies(path: str) -> list[dict[str, Any]]:
    """Replies from a returned register: observation id, position and text, for every row that has one."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise ReplyError("The file is not a readable Excel workbook.") from exc
    out: list[dict[str, Any]] = []
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        header = None
        for row in rows:
            cells = [str(c or "").strip().lower() for c in row]
            if "id" in cells and any("reply" in c for c in cells):
                header = cells
                break
        if header is None:
            continue
        i_id = header.index("id")
        i_reply = next(i for i, c in enumerate(header) if "reply" in c)
        i_pos = next((i for i, c in enumerate(header) if "position" in c or "status of compliance" in c), None)
        for row in rows:
            if row is None or len(row) <= i_id:
                continue
            oid = str(row[i_id] or "").strip()
            if not _ID.match(oid):
                continue
            reply = str(row[i_reply] or "").strip() if len(row) > i_reply else ""
            raw_pos = str(row[i_pos] or "").strip() if i_pos is not None and len(row) > i_pos else ""
            pos = position(raw_pos) or position(reply.split(".")[0])
            if not reply and not pos:
                continue
            out.append({"observation_id": oid, "reply": reply[:2000], "position": pos or "clarified"})
    wb.close()
    return out


def compliance(earlier: dict[str, Any], later: dict[str, Any], replies: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Each observation of the earlier review, its reply, and what the later review found."""
    found = {o["id"] for o in later["observations"]}
    rows = []
    for o in earlier["observations"]:
        r = replies.get(o["id"])
        still = o["id"] in found
        pos = r["position"] if r else None
        if pos == "complied":
            outcome = "not_borne_out" if still else "verified"
        elif pos == "partly_complied":
            outcome = "still_open" if still else "verified"
        elif pos in ("not_agreed", "clarified"):
            outcome = "disputed" if still else "resolved_anyway"
        else:
            outcome = "no_reply" if still else "resolved_without_reply"
        rows.append({
            "id": o["id"], "check_id": o["check_id"], "severity": o["severity"], "title": o["title"],
            "chainage": o.get("chainage"), "position": pos, "reply": r["reply"] if r else "", "still_found": still,
            "outcome": outcome,
        })
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    return {"rows": rows, "counts": counts, "replies": sum(1 for r in rows if r["position"])}
