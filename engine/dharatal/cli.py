"""Command line: review a submission, write a synthetic package, run the benchmark, start the server."""

from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dharatal", description="Evidence-linked review of National Highway DPRs.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("review", help="Review the DPR submission in a folder.")
    p.add_argument("folder")
    p.add_argument("-o", "--out", help="Write the full result as JSON to this file.")
    p.add_argument("--xlsx", help="Write the observation register as a workbook.")
    p.add_argument("--docx", help="Write the observation letter as a Word document.")
    p.add_argument("--online", action="store_true", help="Allow fetching the ground layer (needs DHARATAL_OVERPASS_URL).")

    p = sub.add_parser("synth", help="Write a synthetic DPR package.")
    p.add_argument("out_dir")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--clean", action="store_true", help="Write a package without seeded errors.")

    p = sub.add_parser("benchmark", help="Run the seeded-error benchmark.")
    p.add_argument("--seeds", type=int, nargs="*", default=[7, 11, 23])
    p.add_argument("--md", help="Write the result as Markdown to this file.")
    p.add_argument("--json", help="Write the result as JSON to this file.")

    p = sub.add_parser("serve", help="Start the review server.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)

    if args.command == "review":
        from .pipeline import run_review

        result = run_review(args.folder, allow_network=args.online, progress=lambda m, f: print(f"[{f:4.0%}] {m}", file=sys.stderr))
        s = result["summary"]
        print(
            f"{result['coverage']['files']} files, {result['coverage']['records']} records, "
            f"{result['coverage']['items_examined']} items examined in {result['duration_s']} s"
        )
        print(f"{s['total']} observations: " + ", ".join(f"{v} {k}" for k, v in s["by_severity"].items()))
        for o in result["observations"]:
            print(f"  [{o['severity']:<8}] {o['check_id']:<7} {o['title']}")
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(result, fh, indent=1)
        if args.xlsx:
            from .export.register import write_register

            write_register(result, args.xlsx)
        if args.docx:
            from .export.letter import write_letter

            write_letter(result, args.docx)
        return 0

    if args.command == "synth":
        from .synth import generate

        info = generate(args.out_dir, seed=args.seed, seeded=not args.clean)
        print(f"Wrote {args.out_dir} with {len(info['errors'])} seeded errors.")
        return 0

    if args.command == "benchmark":
        from .benchmark import run_benchmark, to_markdown

        result = run_benchmark(args.seeds)
        print(
            f"Seeded {result['seeded_errors']}, detected {result['detected']} (recall {result['recall']:.1%}), "
            f"evidence located {result['evidence_located']}, false alarms on clean {result['false_alarms_on_clean']}"
        )
        for r in result["runs"]:
            for row in r["rows"]:
                if not row["detected"]:
                    print(f"  seed {r['seed']} MISSED {row['id']}: {row['what']}")
            for o in r["clean_observations"]:
                print(f"  seed {r['seed']} FALSE ALARM {o['check_id']}: {o['title']}")
        if args.md:
            with open(args.md, "w", encoding="utf-8") as fh:
                fh.write(to_markdown(result))
        if args.json:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump(result, fh, indent=1)
        return 0 if result["detected"] == result["seeded_errors"] and result["false_alarms_on_clean"] == 0 else 1

    if args.command == "serve":
        import uvicorn

        uvicorn.run("dharatal.api.app:app", host=args.host, port=args.port)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
