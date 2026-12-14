# Dharatal

**Evidence-linked review of National Highway Detailed Project Reports.**
Built for the NHAI Innovation Hackathon 8.0. Live at https://dharatal.pallabdas.me, open to anyone without a sign-in.

Dharatal (धरातल, "ground level") reads a DPR submission and tests every claim three ways:

1. **Against the DPR itself.** Do the schedules, the report, the drawings and the estimate agree? Is the arithmetic right?
2. **Against the codes.** Do design values meet the IRC and MoRTH limits?
3. **Against the ground.** Does the highway have a structure wherever its alignment crosses a watercourse, a water body, a railway or a classified road? Does the DPR address forest crossings and nearby protected areas?

The third test is what other DPR checkers do not do. A DPR can agree with itself in every volume and still be wrong: if a stream was missed, the schedule, the drawings and the estimate are all wrong together. Dharatal lays the submitted alignment over map data and finds the crossing that has no structure.

Every finding is an observation with its evidence (document, page, table, row, value), the requirement relied upon, a severity (Critical, Major, Minor, Advisory) and a suggested compliance action. Every finding is machine-generated and marked for review by the officer. The tool assists the reviewer. It does not decide.

![The review workbench: corridor strip, observation list, and the cited page with the row outlined](docs/img/workbench.png)

## What the officer gets

| | |
|---|---|
| **Synthetic workload** | The hosted site also carries four synthetic packages beside the demo (`DHARATAL_PORTFOLIO=1`), each the same open-map centre line with another seed and other errors left in: one fully decided with its letter issued, one resubmitted with the consultant's replies checked, one half way, one untouched. Officers, consultants and decisions are invented. |
| **Home** | The public page says what Dharatal does, on the live demo review, and leads into the workbench. The workbench has a left sidebar with every page, a switcher for the review being worked on, a count of findings that need a decision, and ⌘K search across pages and findings. |
| **Dashboard** | The officer's home. It opens with the work: where the submission stands (submitted, PIU review, letter, compliance), what waits for a decision with a Review next button, a review clock against the office's own target, and whether the letter can be issued. Below, the review explained: the six headline figures, findings per kilometre, the five kinds of check, the checks that fired, what was read, R1 against R2 and the benchmark. |
| **3D map** | The alignment over real terrain (MapLibre with open elevation tiles), every finding raised as a column at its chainage and coloured by severity, the crossings and the forest, protected and water areas, with a fly-through along the corridor. |
| **Review** | 83 checks over every row of every table: arithmetic, the estimate's formulas, the pavement quantity take-off, agreement between volumes, land acquisition and right of way, the traffic chapter (count duration, design msa, PCU totals, lanes against design-year traffic, the IRC:37 floors for growth rate and subgrade CBR), the EIRR and its sensitivity cases, flood clearance and six-lane width of new bridges, sight distance over crests and the spacing of grade changes, grade separation at NH and SH crossings, median opening spacing and length, superelevation on flat curves, paved shoulder width, granular layer thickness, access of village roads, pedestrian crossings near schools and hospitals, the environmental clearance trigger, forest, protected areas and water bodies on the ground, the IRC and MoRTH rule pack, completeness, and the crossings of the alignment on the ground. Each finding cites the page, table, row or cell, and the workbench opens the page with the row outlined. Scanned pages are read by Sarvam Vision. |
| **Drawings and slides** | The structure boxes of the plan and profile sheets (existing and proposed chainage, type, proposal, span) and the title blocks of GADs are read into the structure lists, even from drawing volumes of several hundred megabytes. The appraisal (PATSC) slide deck is read too: its tables of bridges, junctions and costs join the same comparisons. A span or chainage in a drawing that differs from Schedule B, or a structure drawn but not scheduled, becomes an observation that opens the sheet. |
| **Weight** | A crossing with no structure is priced at the DPR's own rates: what it would cost as a change of scope. An arithmetic error in the BOQ carries the rupees by which it over- or understates the estimate, and the review header and the note add up those that stand. |
| **Decide** | Accept, reject (with a remark) or refer each finding, typed, dictated or from the keyboard (j/k to move, a to accept, f to refer). The decision log is hash-chained, so a later edit shows; issuing the letter numbers it and enters the SHA-256 of the file in the same log. |
| **Board** | Every observation in the latest submission of each project on one board: to review, referred, accepted, rejected. The most severe come first, with the cost of a missing structure on its card. Move a card to record the decision (a rejection asks for the remark); open it to see the evidence. |
| **Proof** | The Proof page runs the seeded-error benchmark on the server and lists every check with the clause it relies on and how many of its planted errors it found, with the findings it raised on clean packages (none). |
| **Resubmission** | Resolved, still open and new findings; the consultant's replies read back from the returned register, and every "complied" that the checks still find. |
| **Issue** | Observation register (Excel), letter to the consultant (issued with a number and entered in the log), note for approval and site verification sheet (Word), each optionally bilingual, and the observations on the map as KML for Google Earth. |
| **Languages** | Every finding in Hindi or nine other Indian languages, read aloud, with numbers guarded (Sarvam AI). |
| **Across projects** | A Neo4j review graph: findings carried over without correction, checks that fail across projects and consultants, structures traced through every list, and questions in plain words (Ask). |
| **Trust** | Officer agreement per check from the decision log; a seeded-error benchmark; a coverage statement of what was and was not read. |

## Results on the seeded-error benchmark

| Measure | Value |
|---|---|
| Seeded errors (4 synthetic packages, 64 each) | 256 |
| Detected | 256 |
| Detected with evidence in the document that holds the error | 256 |
| Observations raised on the 4 clean packages (false alarms) | 0 |
| Review time per package (9 files, 537–560 records) | about 1 second |

The benchmark shows that each check finds what it is designed to find and stays silent on a consistent package. It does not measure accuracy on a real DPR. See [docs/BENCHMARK.md](docs/BENCHMARK.md).

## Calibration on the hackathon sample DPR

The engine also runs end to end on the sample DPR that NHAI provided: all 15 files of the five folders, about 650 PDF pages, 39 slides and 84 worksheets, about 3,800 records and about 9,400 items examined in under two minutes on a laptop. The plan and profile volume, the road furniture set and the PATSC slide deck, which earlier runs read as text with no records, now give structure lists that are compared with the schedules. The first run exposed what synthetic documents hide: headings over many rows, two chainage systems in one DPR, and estimate formulas that no printed copy shows. The readers and checks were changed for each, and the number of observations fell by about four fifths while the benchmark stayed at full recall with no false alarm. The sample is not in this repository and no value from it is quoted. See [section 3 of the technical documentation](docs/TECHNICAL.md#3-performance-and-accuracy-assessment).

## Quick start

Requirements: Python 3.11 or later with [uv](https://docs.astral.sh/uv/), and Node.js 20 or later for the workbench.

```bash
cd engine
uv venv --python 3.11
uv pip install -e ".[dev]"
```

Write a synthetic DPR with 64 seeded errors and review it:

```bash
.venv/bin/dharatal synth ../data/demo
.venv/bin/dharatal review ../data/demo --xlsx ../data/demo-register.xlsx --docx ../data/demo-letter.docx
```

Run the tests and the benchmark:

```bash
.venv/bin/python -m pytest -q
.venv/bin/dharatal benchmark
```

Run the end-to-end tests of the workbench (Playwright, against the real server with a stand-in for the Sarvam API; set `NEO4J_URI` to include the graph):

```bash
cd ../web && npm install && npm run build && npx playwright install chromium && npm run e2e
```

Start the workbench:

```bash
cd ../web && npm install && npm run build
cd ../engine && .venv/bin/dharatal serve
```

Open http://127.0.0.1:8000 and choose **Load demo project**.

The demo loads a synthetic DPR with 64 planted errors (R1) and a resubmission that corrects ten of them (R2).

| | |
|---|---|
| ![Corridor map with crossings and their status](docs/img/corridor-map.png) | ![Changes between two submissions](docs/img/changes.png) |
| The alignment over map features. A red ring is a crossing with no structure in the DPR. | Resolved, still open and new observations between R1 and R2. |

The consultant answers in the exported register (a reply and a position for each observation). **Import replies** reads it back, and the Changes tab of the resubmission lists every observation claimed as complied that the checks still find.

For work on the workbench, run `npm run dev` in `web/`. The dev server proxies `/api` to port 8000.

## Deployment

`render.yaml` deploys the workbench and a private Neo4j service on Render; `docker compose up --build` runs the same pair on one machine. See [docs/DEPLOY.md](docs/DEPLOY.md).

## Reviewing a real submission

Put the files of the submission in one folder (PDF, XLSX, PPTX, KML or KMZ; sub-folders are read) and run `dharatal review <folder>`, or upload them in the workbench. A zip of the files can be uploaded as it is.

For the ground checks the engine needs the alignment (KML or KMZ in the submission) and a ground layer. The ground layer is a file, `ground_layer.json`, in the submission folder. To let the engine fetch it from an Overpass server of your choice, set `DHARATAL_OVERPASS_URL` and `DHARATAL_GROUND=online`. Only a coarse bounding box leaves the machine. Older layers containing only lines still work. The review reports which polygon checks it skipped and why.

## Indian languages

With a Sarvam AI key (`SARVAM_API_KEY`), the workbench shows each observation in Hindi or nine other Indian languages, reads it aloud, takes the officer's remark by dictation, and exports a bilingual observation letter. A translation is kept only if it holds every number of the English text and no other; the English governs. See [Indian languages](docs/TECHNICAL.md#indian-languages-sarvam-ai). With `DHARATAL_OCR=sarvam`, scanned pages are read by Sarvam Vision and their tables join the checks ([Scanned pages](docs/TECHNICAL.md#scanned-pages-sarvam-vision)).

## Review graph

With Neo4j (`NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`), every review is also written as a graph of findings, documents, checks, clauses, structures, crossings and consultants. The **Insights** page shows findings carried over from one submission to the next without correction, the checks that fail across projects and for the same consultant, and the clauses relied upon most. Each review gets a **Links** tab: the review as a network, the documents that hold the findings, and a trace of every structure through the lists that name it. An **Ask** tab answers questions about the review, typed or spoken in English or an Indian language: suggested questions run fixed queries, and free questions are turned into a read-only Cypher query by Sarvam's model, with the rows shown as the answer. See [The review graph](docs/TECHNICAL.md#the-review-graph-neo4j) and [Asking the review graph](docs/TECHNICAL.md#asking-the-review-graph).

| | |
|---|---|
| ![Links tab: the review as a network from the Neo4j graph, with documents ranked by findings and a structure traced through its lists](docs/img/links.png) | ![Insights: officer agreement, findings carried over without correction, checks that fail most often](docs/img/insights.png) |
| Links: findings, documents, checks and structures of one review. | Insights across reviews and projects. |

## Data policy

The sample DPR that NHAI provides for the hackathon must not be shared or published. **It is not in this repository**, and `.gitignore` keeps `data/` out. Everything here runs on synthetic documents written by `dharatal synth`. The demo corridor uses open map data (© OpenStreetMap contributors, ODbL) for the centre line of an existing road and the nearby lines and places. The forest, wildlife sanctuary and tank polygons are synthetic.

## Repository layout

```
engine/dharatal/
  ingest/      PDF, XLSX, PPTX and alignment readers; table normaliser; document classifier
  extract/     tables to typed records with provenance; parameters from text; structures from drawings
  frames.py    existing chainage and design chainage, and the conversion between them
  checks/      arithmetic, workbook formulas, quantity take-off, cross-document, code, completeness, ground
  geo/         alignment geometry, ground features, crossings and polygon spans
  packs/       editable YAML: header vocabulary, parameters, rule pack, completeness
  export/      observation register (XLSX), observation letter (DOCX)
  synth/       synthetic DPR generator with seeded errors
  lang.py      Indian languages through Sarvam AI (translation, read-out, dictation) with a number guard
  ocr.py       scanned pages through Sarvam Vision
  graph.py     Neo4j review graph;  ask.py  questions to it
  costing.py   cost of an omitted structure at the DPR's rates;  replies.py  the consultant's replies
  api/         HTTP API
  benchmark.py seeded-error benchmark
web/           review workbench (React)
docs/          research, product plan, concept note, technical documentation
samples/       sample outputs from the synthetic package
```

## Documentation

- [Concept note](docs/CONCEPT_NOTE.md): the solution, methodology, technology stack and intended application.
- [Technical documentation](docs/TECHNICAL.md): architecture, validation logic, accuracy assessment, limitations, further development.
- [Benchmark](docs/BENCHMARK.md): the seeded errors and what each one raised.
- [Sample outputs](samples/README.md): observation register, observation letter and the full result for the synthetic package.
- [Deployment](docs/DEPLOY.md): Render Blueprint, Compose, settings.
- [Research notes](docs/RESEARCH.md): the problem statement, past hackathons, other entries, NHAI's systems.
- [Product plan](docs/PRODUCT_PLAN.md): users, scope, integrations, roadmap, risks.

## Limits

- The checks were developed on synthetic documents and calibrated on one real DPR. Layouts of other consultants will need additions to the header vocabulary.
- Tables in very large drawing PDFs are not read; their text is, with the place of each word, and the structure boxes and GAD title blocks on them are read from it. The result says which documents were read as text only.
- The drawing reader finds most structure boxes on a plan and profile sheet, not all: a box whose text runs into the map labels is missed. So a structure that seems absent from the drawings is not reported; a drawn structure that the schedules lack, and a span or chainage that differs, are.
- Scanned pages are read only with Sarvam Vision turned on (`DHARATAL_OCR=sarvam`); otherwise, and for drawing volumes, they are listed for manual review.
- Code limits in the starter rule pack must be verified against licensed copies of the codes before operational use. Each rule shows its status.
- Ground findings rest on open map data. They are leads for site verification, not facts.

## Licence

All rights reserved. The source is published for evaluation in the hackathon.
