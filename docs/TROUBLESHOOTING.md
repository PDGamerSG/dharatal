# Troubleshooting

## Setup

| Problem | Cause | Fix |
| --- | --- | --- |
| `uv: command not found` | uv is not installed | Install it from https://docs.astral.sh/uv/ and run `uv venv --python 3.11` again |
| `uv venv` cannot find Python 3.11 | No interpreter of that version | `uv python install 3.11`, then `uv venv --python 3.11` |
| `npm ci` stops on install scripts | A user `.npmrc` that blocks install scripts | Run it with your normal settings in a clean shell, or `npm ci --ignore-scripts` (the Dockerfile does the same) |
| `dharatal serve` answers 404 at `/` | `web/dist` does not exist, so only the API is served | `cd web && npm ci && npm run build`, or set `DHARATAL_WEB_DIR` |
| `npm run e2e` says the browser is missing | Playwright browsers are not installed | `npx playwright install chromium` once |
| Port 8000 is in use | Another server runs on it | `dharatal serve --port 8010` |

## Reviews

| Problem | Cause | Fix |
| --- | --- | --- |
| The ground checks are skipped | No alignment, or no ground layer | Add the KML or KMZ alignment and a `ground_layer.json`, or set `DHARATAL_OVERPASS_URL` and `DHARATAL_GROUND=online`. The review says which polygon checks it skipped and why |
| The Overpass server returns an error page | The server is busy or refuses the client | Use another Overpass mirror in `DHARATAL_OVERPASS_URL`, or put a saved `ground_layer.json` in the submission |
| A document shows "tables not read" | The PDF is above `DHARATAL_LARGE_PDF_MB` or the table reader cannot parse it | Its text, structure boxes and GAD title blocks are still read. Raise the limit to read its tables, at the cost of time |
| Pages are listed for manual review (CP-05) | Scanned pages with no text layer | Set `SARVAM_API_KEY` and `DHARATAL_OCR=sarvam`, or review them by hand |
| A consultant's table is not understood | Headings the vocabulary does not know | Add the heading to `engine/dharatal/packs/synonyms.yaml`. The coverage statement counts tables not understood |
| Many structures "not in" one document | That document is a partial list, or uses the other chainage | Check the chainage note in the review header; partial lists such as drawings and slides are never reported as missing a structure |

## Services

| Problem | Cause | Fix |
| --- | --- | --- |
| Translations and read-out do not appear | No `SARVAM_API_KEY` | Set it and restart. The Services page shows whether it is configured |
| A translation is not shown | The number guard rejected it | A translation is kept only if it holds every number of the English text. The English governs |
| Insights and Links are empty | No Neo4j configured or reachable | Set `NEO4J_URI` (or `NEO4J_HOST`), `NEO4J_USERNAME` and `NEO4J_PASSWORD`. **Test the connections** on the Services page shows the error |
| Every page asks for a password | `DHARATAL_PASSWORD` is set | Enter it with any user name, or unset it |
