# Third-party notices

Dharatal uses the components below. Each keeps its own licence. Versions are those in `web/package-lock.json` and the engine's environment at the time of writing.

## Bundled in the workbench

| Component | Licence | Notes |
| --- | --- | --- |
| Geist and Geist Mono (`@fontsource-variable/geist`, `@fontsource-variable/geist-mono`) | SIL Open Font License 1.1 | Fonts served with the workbench |
| Overpass (`@fontsource-variable/overpass`) | SIL Open Font License 1.1 | Font served with the workbench |
| Mukta (`@fontsource/mukta`) | SIL Open Font License 1.1 | Devanagari font for Indian-language text |
| React, React DOM, React Router | MIT | |
| Base UI, shadcn, class-variance-authority, cmdk, Sonner, zustand, NumberFlow | MIT | |
| Tailwind CSS | MIT | |
| Recharts | MIT | |
| Lucide icons (`lucide-react`) | ISC | |
| MapLibre GL JS | BSD-3-Clause | Corridor map and 3D terrain |
| Neo4j Visualization Library (`@neo4j-nvl/base`, `@neo4j-nvl/react`) | Neo4j NVL licence agreement | Licensed for use with Neo4j Aura or Neo4j commercial products. See `web/node_modules/@neo4j-nvl/base/LICENSE.txt` |

## Engine and server

| Component | Licence |
| --- | --- |
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| pdfplumber | MIT |
| pypdfium2 (and PDFium) | BSD-3-Clause and Apache-2.0 |
| openpyxl | MIT |
| ReportLab | BSD |
| python-docx | MIT |
| Shapely (and GEOS) | BSD-3-Clause (GEOS: LGPL-2.1) |
| HTTPX | BSD-3-Clause |
| PyYAML | MIT |
| Neo4j Python driver | Apache-2.0 |
| Neo4j Community server (Docker image `neo4j`, `deploy/neo4j/`) | GPL-3.0 |

## Data

| Data | Licence |
| --- | --- |
| Centre line, roads, waterways and places of the demo corridor | © OpenStreetMap contributors, Open Database License (ODbL) 1.0 |
| Base map style on the 3D map (OpenFreeMap, `tiles.openfreemap.org`) | OpenFreeMap terms; map data © OpenStreetMap contributors (ODbL) |
| Terrain tiles on the 3D map (Mapterhorn, `tiles.mapterhorn.com`) | See https://mapterhorn.com/attribution |

The forest, wildlife sanctuary and tank polygons of the demo are synthetic. The NHAI sample DPR is not in this repository.
