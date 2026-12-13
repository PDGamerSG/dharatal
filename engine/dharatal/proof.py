"""What the checks are and how they score: the catalogue of every check and the seeded-error benchmark per check.

The benchmark writes synthetic DPRs with known errors, reviews them, and counts what was found (see
``benchmark``). Here its rows are grouped by check, and every check the pipeline runs is listed with the
clause it relies on, taken from the rule pack or from the observations it raised.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import __version__
from .benchmark import run_benchmark
from .checks.code import load_rules
from .extract.lexicon import load_pack
from .pipeline import run_review
from .synth import generate

SEEDS = [7, 11, 23, 42]
# The basis of checks that raised nothing in the sample review, by check or by category.
FALLBACK = {
    "EN-01": ("EIA Notification, 2006 (S.O. 1533(E)), Schedule item 7(f), as amended by S.O. 2559(E) of 22.08.2013", "cross_checked"),
    "arithmetic": ("Arithmetic accuracy of schedules and estimates", "n/a"),
    "workbook": ("Arithmetic accuracy of schedules and estimates", "n/a"),
    "ground": ("Agreement of the DPR with site conditions", "n/a"),
}
_ROOT = Path(__file__).parent


def fingerprint() -> str:
    """Changes whenever a check, the rule pack or the synthetic generator changes, so a cached proof goes stale."""
    h = hashlib.sha256(__version__.encode())
    for folder in ("checks", "packs", "synth", "extract"):
        for path in sorted((_ROOT / folder).rglob("*")):
            if path.suffix in (".py", ".yaml", ".json") and path.is_file():
                h.update(path.name.encode())
                h.update(path.read_bytes())
    for name in ("pipeline.py", "benchmark.py", "proof.py"):
        h.update((_ROOT / name).read_bytes())
    return h.hexdigest()[:16]


def build(seeds: list[int] | None = None, work_dir: str | None = None) -> dict[str, Any]:
    seeds = seeds or SEEDS
    work = work_dir or tempfile.mkdtemp(prefix="dharatal-proof-")
    bench = run_benchmark(seeds, os.path.join(work, "bench"))

    # One seeded review gives the list of checks and the clause each observation cites.
    sample = os.path.join(work, "catalogue")
    generate(sample, seed=seeds[0], seeded=True)
    review = run_review(sample)
    clauses: dict[str, dict[str, str]] = {}
    for rule in load_rules()["rules"]:
        c = rule["clause"]
        clauses[rule["id"]] = {"ref": f"{c['code']}, {c['ref']}", "status": rule.get("status", "to_verify")}
    for o in review["observations"]:
        req = o.get("requirement") or {}
        if o["check_id"] not in clauses and req.get("ref"):
            clauses[o["check_id"]] = {"ref": req["ref"], "status": req.get("status") or "n/a", "basis": req.get("basis") or ""}

    per_check: dict[str, dict[str, Any]] = defaultdict(lambda: {"seeded": 0, "detected": 0, "located": 0, "errors": []})
    for run in bench["runs"]:
        for row in run["rows"]:
            check = row["expect"][0]
            p = per_check[check]
            p["seeded"] += 1
            p["detected"] += row["detected"]
            p["located"] += row["evidence_in_right_document"]
            if row["what"] not in p["errors"]:
                p["errors"].append(row["what"])
    false_alarms: dict[str, int] = defaultdict(int)
    for run in bench["runs"]:
        for o in run["clean_observations"]:
            false_alarms[o["check_id"]] += 1

    checks = []
    for c in review["checks"]:
        cid = c["check_id"]
        p = per_check.get(cid, {"seeded": 0, "detected": 0, "located": 0, "errors": []})
        clause = clauses.get(cid) or {}
        if not clause:
            ref = FALLBACK.get(cid) or FALLBACK.get(c["category"])
            if ref is None and c["category"] == "completeness":
                basis = load_pack("completeness_nh_dpr.yaml")["basis"]
                ref = (basis["ref"], basis["status"])
            if ref:
                clause = {"ref": ref[0], "status": ref[1]}
        checks.append({
            "check_id": cid, "title": c["title"], "category": c["category"],
            "examined": c["examined"], "skipped_reason": c.get("skipped_reason"),
            "clause": clause.get("ref"), "clause_status": clause.get("status"),
            "seeded": p["seeded"], "detected": p["detected"], "located": p["located"], "errors": p["errors"],
            "false_alarms": false_alarms.get(cid, 0),
        })
    runs = bench["runs"]
    return {
        "fingerprint": fingerprint(),
        "seeds": seeds,
        "packages": len(runs),
        "seeded_errors": bench["seeded_errors"],
        "detected": bench["detected"],
        "recall": bench["recall"],
        "evidence_located": bench["evidence_located"],
        "false_alarms_on_clean": bench["false_alarms_on_clean"],
        "errors_per_package": runs[0]["seeded"] if runs else 0,
        "review_seconds": [min(r["seeded_seconds"] for r in runs), max(r["seeded_seconds"] for r in runs)] if runs else None,
        "items_examined": [min(r["items_examined"] for r in runs), max(r["items_examined"] for r in runs)] if runs else None,
        "checks": checks,
    }
