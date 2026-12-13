# Deployment

Dharatal runs as one web service (engine, API and workbench in one image) and, for the review graph, one Neo4j
server. The repository carries a Render Blueprint for both and a Compose file that mirrors it on one machine.

## Render

`render.yaml` creates:

| Service | Type | Plan | Disk | Role |
|---|---|---|---|---|
| `dharatal` | Web service, Docker (`Dockerfile`) | Standard (2 GB) | 20 GB at `/var/data` | Workbench, API, review engine, SQLite store, uploaded submissions |
| `dharatal-neo4j` | Private service, Docker (`deploy/neo4j/Dockerfile`) | Standard (2 GB) | 10 GB at `/data` | Review graph. Reachable only from the private network |

Both run in Singapore, the Render region nearest to India.

1. In the Render Dashboard choose **New > Blueprint** and pick this repository.
2. Enter the two values the Blueprint asks for:
   - `SARVAM_API_KEY`: the Sarvam AI key for translation, read-out, dictation and wording. Leave it empty to run without them.
   - `DHARATAL_PASSWORD` is not in the Blueprint: the hosted demonstration is open so that anyone can try it. Add it under Environment to ask for a password (any user name is accepted with it).
3. Apply. Render generates the Neo4j password (`GRAPH_PASSWORD`) and passes it, with the private host name of
   the Neo4j service, to the web service.

After the deploy, open **Services** in the workbench and choose **Test the connections**: each configured service
(Sarvam translation and wording, Neo4j) is called once and its answer time shown. `GET /api/services?probe=true`
gives the same as JSON.

On its first start the web service loads the demo project (`DHARATAL_DEMO_ON_START=1`) and fills the graph from
the store. `GET /api/health` is the health check and reports which optional services are on. A push to `main`
redeploys the web service; the Neo4j service is redeployed only by hand.

The store and the uploaded files live on the disk of the web service; the graph can be rebuilt from them at any
time on the Insights page or with `POST /api/graph/sync`.

### Custom domain

The Blueprint attaches `dharatal.pallabdas.me` to the web service (`domains` in `render.yaml`). The DNS record is a
CNAME from `dharatal` to `dharatal.onrender.com.` at the domain's registrar; Render verifies it and issues the
certificate. The workbench and the API share one origin, so no CORS list needs the new name. To use another name,
change `domains` and add the matching CNAME.

### Data on a hosted server

The hackathon's sample DPR must not be shared. Do not upload it to a server that others can reach. A hosted
instance is for synthetic submissions and for the Authority's own documents under its own terms.

## On one machine

```bash
cp .env.example .env        # add SARVAM_API_KEY if you have one
docker compose up --build   # http://localhost:8000
```

## Settings

| Variable | Default | Effect |
|---|---|---|
| `DHARATAL_DATA_DIR` | `data/` in the repository | Store and uploaded submissions |
| `DHARATAL_PORTFOLIO` | unset | `1`: on start, build the synthetic packages B to E that are missing (also `POST /api/demo/portfolio`): four more projects on the NH-753B centre line with other seeds, invented officers' decisions, one issued letter, one resubmission with the consultant's replies, and one untouched |
| `DHARATAL_DEMO_REUSE` | unset | `1`: the demo button returns the finished demo project instead of building another (the open hosted site) |
| `DHARATAL_PASSWORD` | unset | Ask for a password (HTTP Basic) on every page and call except `/api/health` |
| `DHARATAL_DEMO_ON_START` | unset | `1` loads the demo project when the store is empty |
| `SARVAM_API_KEY` | unset | Turns on the Indian-language features and Sarvam wording |
| `DHARATAL_OCR`, `DHARATAL_OCR_MAX_PAGES` | unset, `25` | `sarvam` reads scanned pages with Sarvam Vision, up to the page limit per review |
| `NEO4J_URI` or `NEO4J_HOST` | unset | Turns on the review graph. `NEO4J_HOST` means `bolt://<host>:7687` |
| `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE` | `neo4j`, empty, `neo4j` | Graph credentials |
| `DHARATAL_OVERPASS_URL`, `DHARATAL_GROUND` | unset | Fetch the ground layer from an Overpass server (`DHARATAL_GROUND=online`) |
| `DHARATAL_WEBHOOK_URL`, `DHARATAL_WEBHOOK_SECRET` | unset | POST review and decision events, signed with HMAC-SHA256 |
| `DHARATAL_API_TOKENS` | unset | Comma-separated bearer tokens (16+ characters) for machine clients of the API |
