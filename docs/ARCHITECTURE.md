# Architecture

Dharatal is one Python package (`engine/dharatal`) that holds the review engine, the HTTP API and the command line, and one React application (`web/`) that the API serves as static files. The checks need no other service. Neo4j, Sarvam AI and an Overpass map server add features when they are configured. The validation logic of every check is in [TECHNICAL.md](TECHNICAL.md), section 2.

## Context

Who uses Dharatal and which outside services it talks to.

```mermaid
flowchart LR
  officer["Reviewing officer<br/>NHAI PIU or RO"]
  consultant["DPR consultant<br/>returns the register"]
  dharatal["Dharatal<br/>web service"]
  sarvam["Sarvam AI<br/>translation, speech, OCR"]
  osm["Overpass server<br/>open map data"]
  neo["Neo4j<br/>review graph"]
  other["Other systems<br/>webhook, API tokens"]

  officer -->|"uploads, decides, issues"| dharatal
  consultant -.->|"replies in the Excel register"| dharatal
  dharatal -.-> sarvam
  dharatal -.->|"coarse bounding box only"| osm
  dharatal -.-> neo
  dharatal -.->|"events"| other
```

Dashed arrows are optional. The consultant does not sign in: the officer imports the returned register.

Sources: `engine/dharatal/api/app.py`, `engine/dharatal/lang.py`, `engine/dharatal/ocr.py`, `engine/dharatal/geo/ground.py`, `engine/dharatal/graph.py`, `engine/dharatal/hooks.py`, `engine/dharatal/replies.py`.

## The parts

```mermaid
flowchart LR
  cli["Command line<br/>cli.py"] --> pipe
  api["HTTP API<br/>api/app.py"] --> pipe["Review pipeline<br/>pipeline.py"]
  api --> store[("Store<br/>store.py, SQLite")]
  pipe --> ingest["Readers<br/>ingest/: pdf, xlsx, pptx, kml"]
  pipe --> extract["Extraction<br/>extract/: tables, narrative, drawings"]
  pipe --> frames["Chainage frames<br/>frames.py"]
  pipe --> geo["Ground<br/>geo/"]
  pipe --> checks["Checks<br/>checks/"]
  checks --> packs["Rule packs<br/>packs/*.yaml"]
  api --> export["Exports<br/>export/"]
  api -.-> graphdb["Review graph<br/>graph.py, ask.py"]
  api -.-> lang["Languages and OCR<br/>lang.py, ocr.py"]
  web["Workbench<br/>web/src"] --> api
```

| Part | What it does |
| --- | --- |
| `ingest/` | Reads PDFs (words, tables, row boxes, captions), workbooks (values and formulas), slide decks and the KML or KMZ alignment. A PDF above 60 MB, or one the table reader cannot parse, is read as text with the box of each word. Classifies each file (Schedule A to D, Main Report, estimate, drawings and so on). |
| `extract/` | Maps table headings to roles through the vocabulary in `packs/synonyms.yaml` and turns rows into records that keep their source. Reads stated parameters from prose, and structure boxes and GAD title blocks from drawings. |
| `frames.py` | Builds the conversion between existing and design chainage from every row that prints both. |
| `geo/` | Projects the alignment, finds where it crosses rivers, railways, roads and water bodies, and how long it runs inside forest and protected areas. |
| `checks/` | The 83 checks. Each registers how many items it examined and flagged. |
| `export/` | Observation register (XLSX), letter, note for approval and site verification sheet (DOCX), KML. |
| `store.py` | Projects, reviews, decisions, the hash-chained decision log, replies, wordings and translations in SQLite, with uploads on disk. |

Sources: `engine/dharatal/pipeline.py`, `engine/dharatal/ingest/__init__.py`, `engine/dharatal/extract/`, `engine/dharatal/checks/__init__.py`, `engine/dharatal/store.py`.

## A review, step by step

```mermaid
sequenceDiagram
  participant O as Officer
  participant W as Workbench
  participant A as API
  participant P as Pipeline
  participant S as Store
  O->>W: Upload the files of a submission
  W->>A: POST /api/projects/{pid}/reviews (files or a zip)
  A->>S: Create the review, save the files
  A->>P: run_review(folder) in the background
  P->>P: Read and classify every file
  P->>P: Extract records, resolve chainage frames
  P->>P: Run the checks, sort by severity
  P-->>A: Result with observations and coverage
  A->>S: set_result
  W->>A: GET /api/reviews/{rid}/status (polls progress)
  W->>A: GET /api/reviews/{rid}
  A-->>W: Observations, documents, crossings
  O->>W: Accept, reject or refer
  W->>A: POST /api/reviews/{rid}/decisions
  A->>S: Decision and a log entry chained to the last
```

Sources: `engine/dharatal/api/app.py`, `engine/dharatal/pipeline.py`, `engine/dharatal/store.py`.

## Data model

```mermaid
erDiagram
  projects ||--o{ reviews : "has submissions"
  projects ||--o{ decisions : "has"
  projects ||--o{ decision_log : "records"
  projects ||--o{ wordings : "keeps"
  reviews ||--o{ replies : "receives"
  projects {
    text id
    text name
    text particulars
  }
  reviews {
    text id
    text project_id
    int revision
    text status
    text result
  }
  decisions {
    text project_id
    text observation_id
    text status
    text remark
  }
  decision_log {
    int id
    text project_id
    text observation_id
    text status
    text prev_hash
    text hash
  }
  replies {
    text review_id
    text observation_id
    text position
  }
  translations {
    text key
    text lang
    text text
  }
```

A decision belongs to the project, not to one review, so that it carries over to the next submission when the observation keeps its identifier. The result of a review is stored as JSON.

Sources: `engine/dharatal/store.py`.

## Deployment

```mermaid
flowchart LR
  user["Browser"] --> dns["dharatal.pallabdas.me<br/>CNAME"]
  dns --> web["Render web service<br/>Dockerfile, port 10000"]
  web --> disk[("Disk /var/data<br/>SQLite and uploads")]
  web -->|"private network"| neo["Render private service<br/>deploy/neo4j/Dockerfile"]
  neo --> ndisk[("Disk /data")]
  gh["GitHub main branch"] -.->|"auto deploy"| web
```

The same pair runs on one machine with `docker compose up --build`. See [DEPLOY.md](DEPLOY.md).

Sources: `render.yaml`, `Dockerfile`, `compose.yaml`, `deploy/neo4j/Dockerfile`.
