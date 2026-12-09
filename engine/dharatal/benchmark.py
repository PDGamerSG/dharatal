"""Seeded-error benchmark.

For each seed: write a clean synthetic DPR and a copy with known errors,
review both, and score the result. The clean package measures false alarms.
The seeded package measures recall and whether the evidence points to the
document that holds the error.

The benchmark shows that the checks work as designed on documents of a known
layout. It does not measure accuracy on a real DPR, whose layout and wording
vary; that needs findings confirmed or rejected by an officer.
"""

from __future__ import annotations

import os
import tempfile
import time
from typing import Any

from .pipeline import run_review
from .synth import generate

CHAINAGE_WINDOW_M = 400.0


def _matches(error: dict[str, Any], obs: dict[str, Any]) -> bool:
    if obs["check_id"] not in error["expect"]:
        return False
    if error.get("hint") and error["hint"].lower() not in (obs["title"] + " " + obs["detail"]).lower():
        return False
    if error.get("chainage") is not None:
        if obs.get("chainage") is None or abs(obs["chainage"] - error["chainage"]) > CHAINAGE_WINDOW_M:
            return False
    return True


def score(errors: list[dict[str, Any]], observations: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    matched_ids: set[str] = set()
    for e in errors:
        found = [o for o in observations if _matches(e, o)]
        located = bool(found) and (
            e["document"] == "all"
            or any(ev.get("doc_kind") == e["document"] for o in found for ev in o["evidence"])
        )
        matched_ids.update(o["id"] for o in found)
        rows.append(
            {
                "id": e["id"],
                "what": e["what"],
                "expect": e["expect"],
                "document": e["document"],
                "detected": bool(found),
                "evidence_in_right_document": located,
                "observation": found[0]["title"] if found else None,
                "severity": found[0]["severity"] if found else None,
            }
        )
    detected = sum(r["detected"] for r in rows)
    return {
        "seeded": len(rows),
        "detected": detected,
        "recall": round(detected / len(rows), 4) if rows else None,
        "evidence_located": sum(r["evidence_in_right_document"] for r in rows),
        "observations": len(observations),
        "secondary_observations": len(observations) - len(matched_ids),
        "rows": rows,
    }


def run_benchmark(seeds: list[int] | None = None, work_dir: str | None = None) -> dict[str, Any]:
    seeds = seeds or [7, 11, 23]
    work = work_dir or tempfile.mkdtemp(prefix="dharatal-bench-")
    runs = []
    for seed in seeds:
        clean_dir = os.path.join(work, f"clean-{seed}")
        seeded_dir = os.path.join(work, f"seeded-{seed}")
        generate(clean_dir, seed=seed, seeded=False)
        truth = generate(seeded_dir, seed=seed, seeded=True)["errors"]
        t0 = time.time()
        clean = run_review(clean_dir)
        t1 = time.time()
        seeded = run_review(seeded_dir)
        t2 = time.time()
        s = score(truth, seeded["observations"])
        runs.append(
            {
                "seed": seed,
                "files": seeded["coverage"]["files"],
                "records": seeded["coverage"]["records"],
                "items_examined": seeded["coverage"]["items_examined"],
                "clean_observations": [
                    {"check_id": o["check_id"], "severity": o["severity"], "title": o["title"]} for o in clean["observations"]
                ],
                "clean_seconds": round(t1 - t0, 2),
                "seeded_seconds": round(t2 - t1, 2),
                **s,
            }
        )
    total = sum(r["seeded"] for r in runs)
    detected = sum(r["detected"] for r in runs)
    return {
        "seeds": seeds,
        "seeded_errors": total,
        "detected": detected,
        "recall": round(detected / total, 4) if total else None,
        "evidence_located": sum(r["evidence_located"] for r in runs),
        "false_alarms_on_clean": sum(len(r["clean_observations"]) for r in runs),
        "runs": runs,
    }


def to_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# Seeded-error benchmark",
        "",
        "Produced by `dharatal benchmark`. Each run writes a clean synthetic DPR and a copy with known errors,",
        "reviews both, and scores the result. See `engine/dharatal/synth` for the generator and the answer key.",
        "",
        "## What this shows, and what it does not",
        "",
        "- It shows that each check finds the error it is designed to find, and stays silent on a consistent package.",
        "- It does not measure accuracy on a real DPR. Real documents vary in layout and wording.",
        "  Accuracy on real documents must be measured from findings that an officer confirms or rejects.",
        "",
        "## Result",
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Seeds | {', '.join(str(s) for s in result['seeds'])} |",
        f"| Seeded errors | {result['seeded_errors']} |",
        f"| Detected | {result['detected']} |",
        f"| Recall | {result['recall']:.1%} |",
        f"| Detected with evidence in the document that holds the error | {result['evidence_located']} |",
        f"| Observations raised on the clean packages (false alarms) | {result['false_alarms_on_clean']} |",
        "",
        "| Seed | Files | Records | Items examined | Seeded | Detected | Observations | Review time (s) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in result["runs"]:
        lines.append(
            f"| {r['seed']} | {r['files']} | {r['records']} | {r['items_examined']} | {r['seeded']} | {r['detected']} | {r['observations']} | {r['seeded_seconds']} |"
        )
    lines += [
        "",
        "An error usually raises more than one observation. A bridge whose length is wrong in Schedule B is reported",
        "by the span arithmetic check and again by the comparison with the Main Report and the estimate.",
        "These further observations are true findings, counted above under Observations.",
        "",
        f"## Seeded errors, seed {result['runs'][0]['seed']}",
        "",
        "| Id | Seeded error | Document | Expected check | Detected | Observation raised |",
        "|---|---|---|---|---|---|",
    ]
    for row in result["runs"][0]["rows"]:
        lines.append(
            f"| {row['id']} | {row['what']} | {row['document']} | {', '.join(row['expect'])} | "
            f"{'Yes' if row['detected'] else 'No'} | {(row['observation'] or '-').replace('|', '/')} |"
        )
    for r in result["runs"]:
        if r["clean_observations"]:
            lines += ["", f"## False alarms on the clean package, seed {r['seed']}", ""]
            lines += [f"- {o['check_id']} ({o['severity']}): {o['title']}" for o in r["clean_observations"]]
    return "\n".join(lines) + "\n"
