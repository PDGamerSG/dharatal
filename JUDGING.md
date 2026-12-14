# Judge guide

Each NHAI deliverable and evaluation criterion, the file or command that shows it, and what you should see. Commands run from the repository root on a clean checkout. No API key is needed: every outside service is optional, and the checks run without them.

## Fastest path

| Time | What to do | What you should see |
| --- | --- | --- |
| 1 minute | Open https://dharatal.pallabdas.me/ and choose **Open the live dashboard** | The demo review of a synthetic DPR: findings by severity, each with its page, value and clause |
| 2 minutes | Open **Proof** in the sidebar | Four synthetic DPRs with 64 planted errors each: 256 found, none raised on the clean packages |
| About 10 minutes | `scripts/verify.sh` | Every CI check on your machine, ending with `All checks passed.` |

`scripts/verify.sh` needs Python 3.11 or later with uv, Node.js 20 or later, and Docker (or `SKIP_DOCKER=1`).

## Deliverables of the notice

| Deliverable | Where | What you should see |
| --- | --- | --- |
| 1. Concept note | [`docs/CONCEPT_NOTE.md`](docs/CONCEPT_NOTE.md) | Solution, methodology, technology stack, intended application |
| 2. Working prototype for technical schedule validation and cross-document consistency | https://dharatal.pallabdas.me/ and `cd engine && .venv/bin/dharatal review <folder>` | Observations from checks XD-01 to XD-07 (schedules, report, drawings, estimate and slides against each other) and the rest of the 83 checks |
| 3. Sample outputs with references to documents, pages, tables or drawings | [`samples/`](samples/README.md) | Observation register (Excel), letter (Word) and `result.json`; every observation cites its document, page, table, row or cell |
| 4. Technical documentation: architecture, validation logic, performance and accuracy, limitations, further development | [`docs/TECHNICAL.md`](docs/TECHNICAL.md) sections 1 to 5, [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | One section per item the notice lists |
| 5. Source code with documentation | This repository, [`README.md`](README.md), [`docs/README.md`](docs/README.md) | Engine, API, workbench, tests and every guide |

## Areas of the problem statement

| Area | Evidence | Command or file |
| --- | --- | --- |
| i. Information extraction from reports, schedules, tables, drawings, GADs, BOQs and estimates | PDF, workbook, slide and drawing readers; structure boxes and GAD title blocks | `engine/dharatal/ingest/`, `engine/dharatal/extract/drawings.py` |
| ii. Technical validation against IRC and MoRTH | Rule pack with clause, limit and date in force for each rule | `engine/dharatal/packs/irc_nh_core.yaml`, **Rule pack** page |
| iii. Technical schedule validation against reports, drawings and other documents | Structure reconciliation by chainage and type, particulars compared | `engine/dharatal/checks/crossdoc.py` (XD-02, XD-03) |
| iv. Completeness and consistency | Required volumes and report sections, blank cells, unread pages, counts against lists | `engine/dharatal/checks/completeness.py`, `engine/dharatal/packs/completeness_nh_dpr.yaml` |
| v. Structured observations with evidence, severity, clause and action, marked for review | Observation model with evidence, requirement, severity, action and review note | `engine/dharatal/models.py`, `samples/observation-register.xlsx` |

## Evaluation criteria

| Criterion (marks) | Evidence | Command or file | Expected result |
| --- | --- | --- | --- |
| Innovation level (30) | The DPR is checked against the ground: crossings with no structure, forest and protected areas from the alignment; drawings and slides join the schedule checks | [`docs/CONCEPT_NOTE.md`](docs/CONCEPT_NOTE.md) section 7, [`docs/TECHNICAL.md`](docs/TECHNICAL.md) "Ground" | GT checks raise the seeded omissions S26 to S28 and S34 to S36 |
| Feasibility (30) | Working prototype, live; seeded-error benchmark; run end to end on the NHAI sample | `cd engine && .venv/bin/dharatal benchmark --seeds 7 11 23 42` | `Seeded 256, detected 256 (recall 100.0%), evidence located 256, false alarms on clean 0` |
| Feasibility: tests | Engine unit, layout, pipeline, API, language and graph tests | `cd engine && .venv/bin/python -m pytest -q` | All pass (214 passed, 2 skipped at the time of writing; graph tests skip without Neo4j) |
| Scalability and sustainability (20) | Rules, vocabulary and completeness lists are YAML under version control; stateless review per submission; one Docker image; Render Blueprint | `engine/dharatal/packs/`, `Dockerfile`, `render.yaml` | `docker build .` succeeds and `/api/health` answers |
| Presentation and documentation (20) | README, concept note, technical documentation, architecture diagrams, user guide | [`docs/README.md`](docs/README.md) | Every guide linked from one index |

## Engineering

| Area | Command or file | Expected result |
| --- | --- | --- |
| CI | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | Jobs `engine` (tests and benchmark), `web` (lint and build), `image` (both images build, `/api/health` answers), `e2e` (Playwright against the real server) pass on every pull request |
| Frontend | `cd web && npm ci && npm run lint && npm run build` | Lint clean, build succeeds |
| Deployment | [`Dockerfile`](Dockerfile), [`.env.example`](.env.example), [`render.yaml`](render.yaml) | `docker run --env-file .env.example -p 10000:10000 <image>` serves `/api/health` |
| Data policy | [`.gitignore`](.gitignore), README "Data policy" | The NHAI sample is not in the repository; everything runs on synthetic documents |
| License | [`LICENSE`](LICENSE), [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) | All rights reserved, source published for evaluation |

## Known limits

The [README](README.md#known-limits) lists them. In short: calibrated on one real DPR, and a structure that seems absent from the drawings is not reported because the drawing reader misses some boxes on crowded sheets.
