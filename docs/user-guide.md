# User guide

The workbench has a left sidebar with every page, a switcher for the review being worked on, a count of findings that need a decision, and search across pages and findings (⌘K or Ctrl+K). Every finding is machine-generated and waits for the officer's decision.

| Page | Path | What it does |
| --- | --- | --- |
| Home | `/` | Says what Dharatal does, on the live demo review, and leads into the workbench. |
| Dashboard | `/dashboard` | The officer's home: where the submission stands (submitted, PIU review, letter, compliance), what waits for a decision with a Review next button, a review clock, and whether the letter can be issued. Below it, the review explained: headline figures, findings per kilometre, the kinds of check, what was read, R1 against R2 and the benchmark. |
| 3D corridor map | `/map` | The alignment over terrain, each finding raised as a column at its chainage and coloured by severity, the crossings and the forest, protected and water areas, with a fly-through. |
| Review | `/reviews/:rid` | The review itself, in tabs (below). |
| Board | `/board` | Every observation in the latest submission of each project: to review, referred, accepted, rejected. Move a card to record a decision; a rejection asks for a remark. |
| Projects and uploads | `/projects` | Create a project, upload a submission (PDF, XLSX, PPTX, KML, KMZ or a zip), load the demo, or open a project and its submissions. |
| Graph insights | `/insights` | From the Neo4j graph: officer agreement by check, findings carried over without correction, checks that fail most often, and questions across all projects. |
| Rule pack | `/rules` | Every rule with its clause, limit, the date it is in force from and whether its clause was cross-checked or is still to verify. |
| Proof | `/proof` | Runs the seeded-error benchmark on the server and lists every check with its clause and how many of its planted errors it found. |
| Services | `/services` | Which optional services are configured (Sarvam AI, Neo4j, map server), with **Test the connections**. |

## The review page

| Tab | What it does |
| --- | --- |
| Observations | The list of findings with filters by severity, category and check. Open one to see its evidence: the cited page with the row outlined, the requirement, the action and, for a missing structure, its cost at the DPR's rates. Accept, reject with a remark, or refer. Keys: j and k move, a accepts, f refers. |
| Corridor map | The alignment over map features. A red ring is a crossing with no structure in the DPR. |
| Changes | For a resubmission: resolved, still open and new findings, and the consultant's replies, with every "complied" that the checks still find. **Import replies** reads the returned register. |
| Coverage | What was read and what was not: files, pages, tables understood, checks run and skipped with the reason. |
| Links | The review as a network from the graph, the documents that hold the findings, and a structure traced through every list that names it. |
| Ask | Questions about the review, typed or spoken, in English or an Indian language. |

## Issuing

From the review, export the observation register (Excel), the letter to the consultant, the note for approval and the site verification sheet (Word), each optionally bilingual, and the observations as KML for Google Earth. Issuing the letter numbers it and enters the SHA-256 of the file in the decision log.
