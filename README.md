# Dharatal

**Team members**

- Pallab Das
- Aditya Arnav
- Srirram

Live link: [dharatal.pallabdas.me](https://dharatal.pallabdas.me/)

<p align="center">
  <img src="docs/img/hero.png" width="760"
       alt="Dharatal home page with the headline 'Review a highway DPR in minutes, not months.' beside a demo review card that shows 5 critical, 56 major, 11 minor and 4 advisory findings along the alignment">
</p>

Judges: [JUDGING.md](JUDGING.md) maps each NHAI deliverable and evaluation criterion to a file and a command, and `scripts/verify.sh` runs every check that CI runs.

Dharatal (धरातल, "ground level") helps an NHAI reviewing officer appraise the Detailed Project Report (DPR) of a National Highway. It reads every volume of a submission and tests each claim three ways: against the DPR itself (do the schedules, the report, the drawings and the estimate agree, and is the arithmetic right), against the IRC and MoRTH codes, and against the ground (does the highway have a structure wherever its alignment crosses a stream, a water body, a railway or a classified road). Every finding is an observation with its evidence (document, page, table, row, value), the requirement relied upon, a severity (Critical, Major, Minor, Advisory) and a suggested compliance action. Every finding is machine-generated and marked for the officer's decision: the tool assists the reviewer and does not decide. Built for the NHAI Innovation Hackathon 8.0, open to anyone without a sign-in.

The repository holds the review engine and its HTTP API (`engine/`), the review workbench that officers use in the browser (`web/`), the concept note, technical documentation, benchmark and research (`docs/`), sample outputs from a synthetic DPR (`samples/`), and the deployment files for Render and Docker Compose.

## Features

| Feature | What it does |
| --- | --- |
| Review | 83 checks over every row of every table: arithmetic, the estimate's formulas, the pavement quantity take-off, agreement between volumes, land and right of way, traffic, EIRR, flood clearance, sight distance, grade separation, median openings, junction spacing, the IRC and MoRTH rule pack, completeness, and the crossings of the alignment on the ground. Each finding opens the cited page with the row outlined. |
| Drawings and slides | Reads the structure boxes of plan and profile sheets and the title blocks of GADs, even from drawing volumes of several hundred megabytes, and the appraisal (PATSC) slide deck. A span or chainage in a drawing that differs from Schedule B, or a structure drawn but not scheduled, becomes an observation that opens the sheet. |
| Against the ground | Lays the submitted alignment over map data and finds the crossing that has no structure, forest land the DPR does not mention and a sanctuary within 1 km. A missing structure is priced at the DPR's own rates. |
| Decide and issue | Accept, reject (with a remark) or refer each finding, typed, dictated or from the keyboard. The decision log is hash-chained. Issuing the letter numbers it and enters its SHA-256 in the log. Exports: observation register (Excel), letter, note for approval and site verification sheet (Word), KML. |
| Resubmission | Resolved, still open and new findings between two submissions, with the consultant's replies read back and every "complied" that the checks still find. |
| Dashboard, board and 3D map | The officer's work queue and review clock, a board of every observation across projects, and the alignment over terrain with each finding raised at its chainage. |
| Indian languages | Every finding in Hindi or nine other Indian languages, read aloud, with every number guarded (Sarvam AI). Scanned pages are read by Sarvam Vision. |
| Review graph | A Neo4j graph of findings, documents, checks, clauses, structures and consultants: findings carried over without correction, checks that fail across projects, and questions in plain words. |

## How it works

An officer uploads the files of a submission, and the engine reads, extracts, checks and stores a review that the workbench shows finding by finding.

```mermaid
flowchart TB
  officer["Reviewing officer<br/>browser"]
  subgraph svc["Dharatal web service · one Docker image"]
    direction LR
    web["Workbench<br/>web/src"] --> api["HTTP API<br/>engine/dharatal/api/app.py"]
    api --> pipe["Review pipeline<br/>engine/dharatal/pipeline.py"]
    pipe --> read["Readers<br/>ingest/ and extract/"]
    pipe --> checks["83 checks<br/>engine/dharatal/checks"]
  end
  store[("SQLite store and uploads<br/>projects, reviews, decisions, log")]
  graphdb[("Neo4j<br/>review graph")]
  sarvam["Sarvam AI<br/>translation, speech, OCR"]
  osm["Overpass map server<br/>ground layer, optional"]

  officer --> web
  api --> store
  api -.-> graphdb
  api -.-> sarvam
  pipe -.-> osm
```

The officer works in the workbench, which calls the API. The API stores the upload and starts the review pipeline. The readers turn PDFs, workbooks, slide decks, drawings and the KML alignment into typed records that keep their source (file, page, table, row, cell). The checks compare those records with each other, with the rule pack and with the ground layer, and the pipeline returns the observations, which the API keeps in SQLite with every decision. Neo4j, Sarvam AI and an Overpass server are optional: dashed arrows mark them, and without them the checks still run. [The architecture notes](docs/ARCHITECTURE.md) have the component diagram, the request flow, the data model and the deployment.

## Results

| Measure | Value |
| --- | --- |
| Seeded errors (4 synthetic packages, 64 each) | 256 |
| Detected | 256 |
| Detected with evidence in the document that holds the error | 256 |
| Observations raised on the 4 clean packages (false alarms) | 0 |
| Review time per package (9 files, 537 to 560 records) | about 1 second |

The benchmark shows that each check finds what it is designed to find and stays silent on a consistent package. It does not measure accuracy on a real DPR. See [docs/BENCHMARK.md](docs/BENCHMARK.md).

The engine also runs end to end on the sample DPR that NHAI provided: all 15 files of the five folders, about 650 PDF pages, 39 slides and 84 worksheets, about 3,800 records and about 9,400 items examined in under two minutes on a laptop. The plan and profile volume, the road furniture set and the PATSC slide deck, which earlier runs read as text with no records, now give structure lists that are compared with the schedules. The first run exposed what synthetic documents hide: headings over many rows, two chainage systems in one DPR, and estimate formulas that no printed copy shows. The readers and checks were changed for each, and the number of observations fell by about four fifths while the benchmark stayed at full recall with no false alarm. The sample is not in this repository and no value from it is quoted. See [section 3 of the technical documentation](docs/TECHNICAL.md#3-performance-and-accuracy-assessment).

## Screenshots

The first two were taken from the live site at 1440 × 900 in Chromium, light theme. The others come from the local workbench on the demo project.

<p align="center">
  <img src="docs/img/workbench.png" width="860"
       alt="Review workbench with the corridor strip, the observation list and the cited page with the table row outlined">
  <br><em>The review: corridor strip, observation list, and the cited page with the row outlined.</em>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/img/dashboard.png"
         alt="Dashboard of the demo review with the stages from submitted to compliance and the findings that need a decision"></td>
    <td width="50%"><img src="docs/img/corridor-map.png"
         alt="Corridor map with the alignment, crossings and a red ring at a crossing with no structure"></td>
  </tr>
  <tr>
    <td><em>Dashboard: where the submission stands and what waits for a decision.</em></td>
    <td><em>Corridor map: a red ring is a crossing with no structure in the DPR.</em></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/changes.png"
         alt="Changes between two submissions: resolved, still open and new observations"></td>
    <td width="50%"><img src="docs/img/links.png"
         alt="Links tab: the review as a network from the Neo4j graph, with documents ranked by findings"></td>
  </tr>
  <tr>
    <td><em>Resolved, still open and new observations between R1 and R2.</em></td>
    <td><em>Links: findings, documents, checks and structures of one review.</em></td>
  </tr>
</table>

## Tech stack

| Component | Purpose | License |
| --- | --- | --- |
| Python 3.11, FastAPI, Uvicorn | Review engine, HTTP API and command line | PSF, MIT, BSD-3-Clause |
| pdfplumber, pypdfium2 | PDF words, tables and boxes; text and page images of large or damaged PDFs | MIT; BSD-3-Clause and Apache-2.0 |
| openpyxl | Workbooks read as values and as formulas | MIT |
| Shapely | Alignment geometry, crossings and polygon spans | BSD-3-Clause |
| ReportLab, python-docx | Synthetic DPR documents; letter, note and site sheet | BSD; MIT |
| SQLite | Projects, reviews, decisions and the hash-chained log | Public domain |
| Neo4j and its Python driver | Review graph, Insights and Ask (optional) | GPL-3.0 (Community server); Apache-2.0 (driver) |
| React, Vite, TypeScript, Tailwind CSS | Workbench | MIT; MIT; Apache-2.0; MIT |
| Base UI, shadcn, cmdk, Sonner, Recharts | Components, command menu, toasts and charts | MIT |
| MapLibre GL JS | Corridor map and 3D terrain | BSD-3-Clause |
| Neo4j Visualization Library | Graph view on the Links tab | Neo4j NVL licence agreement |
| Sarvam AI API | Translation, read-out, dictation, wording and OCR (optional) | Commercial API |
| Playwright | End-to-end tests of the workbench | Apache-2.0 |

## Quick start

You need Python 3.11 or later with [uv](https://docs.astral.sh/uv/), and Node.js 20 or later for the workbench. No API key is needed: every outside service is optional. If a step fails, see [the troubleshooting guide](docs/TROUBLESHOOTING.md).

```bash
git clone https://github.com/PDGamerSG/dharatal.git
cd dharatal
cp .env.example .env      # optional; every variable is listed in docs/CONFIGURATION.md
cd engine
uv venv --python 3.11
uv pip install -e ".[dev]"
```

Write a synthetic DPR with 64 seeded errors and review it:

```bash
.venv/bin/dharatal synth ../data/demo
.venv/bin/dharatal review ../data/demo --xlsx ../data/demo-register.xlsx --docx ../data/demo-letter.docx
```

Start the workbench:

```bash
cd ../web && npm ci && npm run build
cd ../engine && .venv/bin/dharatal serve      # http://127.0.0.1:8000
```

Open http://127.0.0.1:8000 and choose **Load demo project**. The demo loads a synthetic DPR with 64 planted errors (R1) and a resubmission that corrects ten of them (R2). For work on the workbench, run `npm run dev` in `web/`; the dev server proxies `/api` to port 8000.

To review a real submission, put its files in one folder (PDF, XLSX, PPTX, KML or KMZ; sub-folders are read) and run `dharatal review <folder>`, or upload them in the workbench. A zip of the files can be uploaded as it is. The ground checks need the alignment (KML or KMZ) and a ground layer: a `ground_layer.json` file in the folder, or `DHARATAL_OVERPASS_URL` with `DHARATAL_GROUND=online`. Only a coarse bounding box leaves the machine.

### Checks

Run every check with one command: `scripts/verify.sh` (`SKIP_DOCKER=1 scripts/verify.sh` without Docker). Or one at a time:

```bash
cd engine && .venv/bin/python -m pytest -q
.venv/bin/dharatal benchmark --seeds 7 11 23 42
cd ../web && npm run lint && npm run build
npm run e2e       # needs `npx playwright install chromium` once
```

The `CI` workflow in `.github/workflows/ci.yml` runs on every push and pull request: `engine` (tests and the benchmark), `web` (lint and build), `image` (builds both images and checks `/api/health`) and `e2e` (Playwright against the real server, with a stand-in for the Sarvam API and a Neo4j service).

### Deploy

`render.yaml` deploys the web service and a private Neo4j service on Render; a push to `main` redeploys the web service. `docker compose up --build` runs the same pair on one machine. See [docs/DEPLOY.md](docs/DEPLOY.md) and [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

## Repository map

| Path | What it holds |
| --- | --- |
| `engine/dharatal/ingest/` | PDF, XLSX, PPTX and alignment readers; table normaliser; document classifier |
| `engine/dharatal/extract/` | Tables to typed records with provenance; parameters from text; structures from drawings |
| `engine/dharatal/frames.py` | Existing and design chainage, and the conversion between them |
| `engine/dharatal/checks/` | Arithmetic, workbook formulas, quantity take-off, cross-document, code, completeness, ground and the rest |
| `engine/dharatal/geo/` | Alignment geometry, ground features, crossings and polygon spans |
| `engine/dharatal/packs/` | Editable YAML: header vocabulary, parameters, rule pack, completeness |
| `engine/dharatal/export/` | Observation register (XLSX), letter, note and site sheet (DOCX), KML |
| `engine/dharatal/synth/` | Synthetic DPR generator with seeded errors |
| `engine/dharatal/api/`, `engine/dharatal/store.py` | HTTP API and the SQLite store behind it |
| `engine/dharatal/lang.py`, `ocr.py`, `graph.py`, `ask.py` | Sarvam AI languages and OCR, Neo4j review graph and questions to it |
| `engine/tests/` | Unit, layout, pipeline, API, language and graph tests |
| `web/` | Review workbench (React) and its Playwright suite (`web/e2e/`) |
| `docs/` | Concept note, technical documentation, benchmark, architecture, guides, research |
| `samples/` | Register, letter and full result from the synthetic package |
| `render.yaml`, `Dockerfile`, `compose.yaml`, `deploy/` | Hosting |

## Documentation

- [Judge guide](JUDGING.md): each NHAI deliverable and evaluation criterion mapped to a command, a file and the expected result.
- [Concept note](docs/CONCEPT_NOTE.md): the solution, methodology, technology stack and intended application.
- [Technical documentation](docs/TECHNICAL.md): architecture, validation logic, accuracy assessment, limitations, further development.
- [Architecture](docs/ARCHITECTURE.md): how the parts fit together, the request flow, the data model and the deployment.
- [Benchmark](docs/BENCHMARK.md): the seeded errors and what each one raised.
- [Sample outputs](samples/README.md): observation register, observation letter and the full result for the synthetic package.
- [User guide](docs/user-guide.md): each page of the workbench and what it does.
- [Configuration](docs/CONFIGURATION.md): every environment variable, its default, and what reads it.
- [Deployment](docs/DEPLOY.md): Render Blueprint, Compose, settings.
- [Troubleshooting](docs/TROUBLESHOOTING.md): setup and review problems and their fixes.
- [Research notes](docs/RESEARCH.md) and [product plan](docs/PRODUCT_PLAN.md): the problem, other entries, NHAI's systems, roadmap and risks.

## Data policy

The sample DPR that NHAI provides for the hackathon must not be shared or published. **It is not in this repository**, and `.gitignore` keeps `data/` out. Everything here runs on synthetic documents written by `dharatal synth`. The demo corridor uses open map data (© OpenStreetMap contributors, ODbL) for the centre line of an existing road and the nearby lines and places. The forest, wildlife sanctuary and tank polygons are synthetic.

## Known limits

- The checks were developed on synthetic documents and calibrated on one real DPR. Layouts of other consultants will need additions to the header vocabulary.
- Tables in very large drawing PDFs are not read; their text is, with the place of each word, and the structure boxes and GAD title blocks on them are read from it. The result says which documents were read as text only.
- The drawing reader finds most structure boxes on a plan and profile sheet, not all: a box whose text runs into the map labels is missed. So a structure that seems absent from the drawings is not reported; a drawn structure that the schedules lack, and a span or chainage that differs, are.
- Scanned pages are read only with Sarvam Vision turned on (`DHARATAL_OCR=sarvam`); otherwise, and for drawing volumes, they are listed for manual review.
- Code limits in the starter rule pack must be verified against licensed copies of the codes before operational use. Each rule shows its status.
- Ground findings rest on open map data. They are leads for site verification, not facts.
- The workbench has end-to-end tests but no unit tests of its own helpers.

## License

All rights reserved. The source is published for evaluation in the hackathon. See [LICENSE](LICENSE) and the [third-party notices](THIRD_PARTY_NOTICES.md).
