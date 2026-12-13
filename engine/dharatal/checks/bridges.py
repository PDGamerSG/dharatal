"""Six-lane provision for new bridges under IRC:SP:84-2019 clause 7.3(ii)(c)."""

from __future__ import annotations

import re

from ..extract.lexicon import lexicon
from ..models import Evidence, Record, Requirement
from .base import ReviewContext, ev, fmt
from .clearances import _pages

BRIDGE_THRESHOLD_PCU = 30_000
_SIX = r"\b(?:6|six)[\s‐‑–-]*lanes?\b(?!\s+(?:project\s+)?(?:roads?|highways?|approaches|bypasses|culverts?)\b)"
_SIX_LANES = re.compile(_SIX, re.I)
_BRIDGE = r"\b(?:(?:major|minor)\s+)?bridges?\b"
_NEW_BRIDGE = re.compile(rf"\b(?:new|proposed)\s+{_BRIDGE}|{_BRIDGE}\s+to\s+be\s+constructed", re.I)
_BRIDGE_WIDTH = re.compile(
    rf"{_SIX}\s+(?:(?:wide|new|proposed)\s+)*{_BRIDGE}|"
    rf"{_BRIDGE}[^.;]{{0,80}}?{_SIX}", re.I)
_EXCLUDED = re.compile(r"\b(?:existing|retained|not|no(?!\.))\b", re.I)


def _six_lane_row(row: Record) -> bool:
    # A width in metres alone does not establish the lane standard.
    if str(row.get("lane_config")).strip().lower() in ("six", "6"):
        return True
    source = row.src()
    return any(_SIX_LANES.search(text) and not _EXCLUDED.search(text)
               for text in (source.snippet, source.caption) if text)


def bridge_width(ctx: ReviewContext) -> None:
    run = ctx.start("STR-08", "New bridges provide for six lanes above 30,000 PCU per day", "code")
    base = [r for r in ctx.of_kind("param") if r.get("name") == "traffic_base_pcu"]
    if not base:
        run.skipped_reason = "No base-year traffic in PCU per day is stated."
        return
    run.examined = len(base)
    busiest = max(base, key=lambda r: r.get("value"))
    traffic = busiest.get("value")
    if traffic <= BRIDGE_THRESHOLD_PCU:
        return

    lex = lexicon()
    bridges = [r for r in ctx.of_kind("structure") if r.scope != "existing" and lex.family(r.get("type")) == "bridge"]
    # Prefer a Schedule B row as the example, even when several volumes list the bridge.
    bridges.sort(key=lambda r: r.doc_kind != "schedule_b")
    for row in bridges:
        run.examined += 1
        if _six_lane_row(row):
            return
    example = ev("Proposed bridge", bridges[0]) if bridges else None
    for source, text in _pages([d for d in ctx.docs if d.kind == "schedule_b"]):
        run.examined += 1
        for sentence in re.split(r"[.;]\s+", text):
            if _BRIDGE_WIDTH.search(sentence) and not _EXCLUDED.search(sentence):
                return
            match = _NEW_BRIDGE.search(sentence)
            if example is None and match and not re.search(r"\bno\s+$", sentence[:match.start()], re.I):
                example = Evidence.from_source("New bridge in Schedule B", match[0], source)
                example.snippet = sentence[max(0, match.start() - 40):match.end() + 100]
    if example is None:
        run.skipped_reason = "No new bridge identified in the structure lists or Schedule B."
        return

    ctx.flag(
        run, key=["bridge-width", traffic], severity="major",
        title=f"No six-lane width shown for new bridges at {fmt(traffic)} PCU per day",
        detail=(f"Base-year traffic of {fmt(traffic)} PCU per day exceeds the threshold of "
                f"{fmt(BRIDGE_THRESHOLD_PCU)} PCU per day. The structure lists and readable Schedule B text "
                "do not identify any new bridge designed to six-lane standards."),
        evidence=[ev("Base-year traffic", busiest, "value", f"{fmt(traffic)} PCU per day"), example],
        requirement=Requirement(
            ref="IRC:SP:84-2019, clause 7.3(ii)(c) (width of new bridges)", basis="code", status="cross_checked",
            text="Where the daily traffic in PCU exceeds 30,000 at the time of feasibility "
                 "study/bidding, the width of new bridge shall be as per 6-lane standards "
                 "vide details given in Fig. 7.3 with footpath. Such bridges shall be indicated in Schedule ‘B’.",
        ),
        action=("Confirm the traffic at feasibility study or bidding. If it exceeds 30,000 PCU per day, "
                "show the six-lane width with footpath for each new bridge in Schedule B and the drawings."),
        subject="Width of new bridges", confidence=0.85,
    )


ALL = [bridge_width]
