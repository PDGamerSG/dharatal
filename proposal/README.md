# Proposal pack

The documents submitted to NHAI Innovation Hackathon 8.0, with the sources that build them.

| File | What it is |
| --- | --- |
| [Dharatal_Proposal.pdf](Dharatal_Proposal.pdf) | Proposal and concept note (10 pages): problem, solution, methodology, coverage of the notice, architecture, sample output, accuracy, deployment, limits ([DOCX](Dharatal_Proposal.docx)) |
| [Dharatal_Technical_Documentation.pdf](Dharatal_Technical_Documentation.pdf) | Technical documentation (18 pages), built from [docs/TECHNICAL.md](../docs/TECHNICAL.md) with the diagrams |
| [Dharatal_Pitch.pptx](Dharatal_Pitch.pptx) | Pitch deck, 20 slides, speaker notes on every slide ([PDF](Dharatal_Pitch.pdf)) |
| [diagrams/](diagrams/) | Architecture, process flow, three tests, user interaction, deployment, scaling and monitoring, as `.excalidraw` scenes and PNG |

The submission zip adds the sample outputs from [samples/](../samples/), the screenshots from [docs/img/](../docs/img/) and an archive of the source. Everything uses synthetic documents; the NHAI sample DPR is not here.

## Rebuilding

- Diagrams: `python3 diagrams-src/make_diagrams.py diagrams`, then `node diagrams-src/export.mjs diagrams` (renders each scene through excalidraw.com in headless Chromium from `web/node_modules/playwright`).
- Proposal and technical documentation: `cd doc-src && npm install && ./render.sh && node tech.js` (LibreOffice converts DOCX to PDF).
- Deck: `cd deck-src && npm install && ./build.sh` (pptxgenjs; renders PNGs and a PDF into `check/` for review).
