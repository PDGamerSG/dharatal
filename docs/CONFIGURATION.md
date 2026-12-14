# Configuration

Dharatal reads its settings from environment variables. Every outside service is optional: without its variables the feature is off and the checks still run. Copy `.env.example` to `.env` and fill in what you use. The hosted values are in `render.yaml`.

## Server and store

| Variable | Default | What it does | Read by |
| --- | --- | --- | --- |
| `DHARATAL_DATA_DIR` | `data/` in the repository | Folder for the SQLite store, uploads and the Proof cache | `engine/dharatal/api/app.py` |
| `DHARATAL_WEB_DIR` | `web/dist` | Built workbench that the API serves | `engine/dharatal/api/app.py` |
| `DHARATAL_CORS` | `http://localhost:5173,http://127.0.0.1:5173` | Origins allowed to call the API (the Vite dev server) | `engine/dharatal/api/app.py` |
| `DHARATAL_PASSWORD` | unset | When set, every page and call except `/api/health` asks for it (HTTP Basic, any user name) | `engine/dharatal/api/app.py` |
| `DHARATAL_API_TOKENS` | unset | Comma-separated bearer tokens for machine clients of the API | `engine/dharatal/hooks.py` |
| `DHARATAL_DEMO_ON_START` | unset | `1` loads the demo project on first start | `engine/dharatal/api/app.py` |
| `DHARATAL_DEMO_REUSE` | unset | `1` keeps the stored demo instead of loading it again | `engine/dharatal/api/app.py` |
| `DHARATAL_PORTFOLIO` | unset | `1` adds four synthetic packages beside the demo | `engine/dharatal/api/app.py` |
| `DHARATAL_PROOF_ON_START` | unset | `1` runs the seeded-error benchmark for the Proof page at start | `engine/dharatal/api/app.py` |
| `PORT` | `10000` in the image | Port of `dharatal serve` in the Docker image | `Dockerfile` |

## Reading the submission

| Variable | Default | What it does | Read by |
| --- | --- | --- | --- |
| `DHARATAL_LARGE_PDF_MB` | `60` | A PDF above this size is read as text only, with the box of each word | `engine/dharatal/ingest/__init__.py` |
| `DHARATAL_OCR` | unset | `sarvam` reads scanned pages with Sarvam Vision. Pages leave the machine | `engine/dharatal/ocr.py` |
| `DHARATAL_OCR_MAX_PAGES` | `25` | Most scanned pages sent per review | `engine/dharatal/ocr.py` |
| `DHARATAL_GROUND` | unset | `online` fetches the ground layer when the submission has no `ground_layer.json` | `engine/dharatal/api/app.py` |
| `DHARATAL_OVERPASS_URL` | unset | Overpass server for the ground layer. Only a coarse bounding box is sent | `engine/dharatal/geo/ground.py`, `engine/dharatal/pipeline.py` |

## Sarvam AI and the wording model

| Variable | Default | What it does | Read by |
| --- | --- | --- | --- |
| `SARVAM_API_KEY` | unset | Translation, read-out, dictation, wording and OCR | `engine/dharatal/lang.py`, `engine/dharatal/llm.py`, `engine/dharatal/ocr.py` |
| `DHARATAL_SARVAM_URL` | `https://api.sarvam.ai` | Base URL of the Sarvam API (the e2e suite points it at a stand-in) | same |
| `DHARATAL_SARVAM_CHAT_MODEL` | `sarvam-105b` | Model for the wording of observations and for Ask | `engine/dharatal/llm.py` |
| `SARVAM_TTS_MODEL` | `bulbul:v3` | Read-out model | `engine/dharatal/lang.py` |
| `SARVAM_TTS_SPEAKER` | `shubh` | Read-out voice | `engine/dharatal/lang.py` |
| `DHARATAL_LLM_URL`, `DHARATAL_LLM_KEY`, `DHARATAL_LLM_MODEL` | unset | Another OpenAI-compatible model for the wording only; takes precedence over Sarvam for it | `engine/dharatal/llm.py` |

## Review graph (Neo4j)

| Variable | Default | What it does | Read by |
| --- | --- | --- | --- |
| `NEO4J_URI` | unset | Bolt URI of the graph, for example `neo4j+s://<id>.databases.neo4j.io` | `engine/dharatal/graph.py` |
| `NEO4J_HOST` | unset | Host name instead of a URI (the Render Blueprint passes the private host) | `engine/dharatal/graph.py` |
| `NEO4J_USERNAME` | `neo4j` | Graph user | `engine/dharatal/graph.py` |
| `NEO4J_PASSWORD` | empty | Graph password | `engine/dharatal/graph.py` |
| `NEO4J_DATABASE` | `neo4j` | Graph database | `engine/dharatal/graph.py` |

## Events to other systems

| Variable | Default | What it does | Read by |
| --- | --- | --- | --- |
| `DHARATAL_WEBHOOK_URL` | unset | Receives an event when a review completes or an officer decides | `engine/dharatal/hooks.py` |
| `DHARATAL_WEBHOOK_SECRET` | unset | Signs each event (HMAC) | `engine/dharatal/hooks.py` |

The **Services** page of the workbench shows which services are configured, and **Test the connections** calls each one once. `GET /api/health` reports the same.
