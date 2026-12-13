# Concept note: Dharatal

NHAI Innovation Hackathon 8.0. Problem statement: AI-enabled solutions that automate the checks in the review and
validation of Detailed Project Reports (DPRs) for National Highway projects.

## 1. The problem, as the notice states it

DPR review is largely manual. The notice lists the results:

- A submission cannot always be examined in full, so review is sample-based.
- The quality of observations depends on the experience and workload of the officer.
- Compliance with IRC codes, MoRTH specifications and circulars is verified by hand against a body of references
  that keeps changing.
- Inconsistencies between the report, the schedules, the drawings and the estimate are hard to find.
- Quantities and costs are checked arithmetically on a sample basis, so errors and duplicated items surface at
  execution.

The cost of a missed error is paid later, as change of scope, cost variation, delay and dispute.

## 2. The idea

A DPR makes thousands of small claims: a bridge at this chainage with this span, a curve of this radius, a total of
this amount. Dharatal tests every claim it can read, three ways.

| Test | Question | Example of what it finds |
|---|---|---|
| Against the DPR itself | Do the volumes agree, and is the arithmetic right? | Schedule B lists a 3 x 25 m bridge; the estimate prices 3 x 20 m. A BOQ amount is not quantity x rate. |
| Against the codes | Do design values meet the limits in force? | A 180 m curve where the absolute minimum is 250 m. A 5.0 m vertical clearance at a vehicular underpass. |
| Against the ground | Does the design account for what is on the site? | The alignment crosses a river at km 51.3 and no structure is listed within 150 m. |

The third test is the new part. A DPR can agree with itself in every volume and still be wrong. If the survey missed
a stream, the schedule, the drawings and the estimate are all wrong together, and no comparison of documents can
see it. Dharatal lays the submitted alignment (KML or KMZ) over map features and reports each watercourse, railway
and classified road that the alignment crosses with no matching structure in the DPR.

## 3. What the officer gets

1. **An observation register.** Each observation has a severity (Critical, Major, Minor, Advisory), the evidence
   (document, page, table, row, cell and value), the requirement relied upon (code and clause, or the rule of
   consistency), and a suggested compliance action.
2. **The page, opened at the row.** The workbench shows the cited PDF page with the row outlined.
3. **A coverage statement.** What was read, what was checked, how many items each check examined, which checks did
   not apply, and which pages could not be read. A check that examined nothing is not reported as passed.
4. **A corridor view.** A strip plan and a map with the crossings, the proposed structures and the observations on
   one chainage axis.
5. **Revision comparison.** When the consultant resubmits, the observations are sorted into resolved, still open
   and new. Officer decisions carry over.
6. **Drafts for issue.** An Excel register and a Word letter to the consultant. Rejected observations are left out.
   A note for approval for the officer who decides, and a site verification sheet for the engineer who checks the
   ground findings.
7. **The weight of an omission.** A crossing with no structure is priced at the DPR's own BOQ rates.
8. **The consultant's replies, checked.** The returned register is read back; every reply of "complied" that the
   checks still find in the resubmission is listed.
9. **Indian languages.** Each finding in Hindi or nine other Indian languages, read aloud, and remarks by
   dictation; bilingual letter and note. Translations are kept only where every number is unchanged.
10. **Patterns across projects.** A review graph shows findings carried over without correction, checks that fail
    across projects and consultants, and answers questions in plain words.
11. **A log that shows tampering.** Officer decisions are hash-chained; the register records the chain's head.
    An issued letter is numbered and its SHA-256 is entered in the same chain.
12. **The effect on the estimate.** Each arithmetic error in the BOQ says by how many rupees it over- or
    understates the estimate, and the review adds up those that stand.
13. **Proof, on the server.** A Proof page runs the seeded-error benchmark and lists every check with the clause
    it relies on and how many of its planted errors it found.
14. **The map in the officer's own tools.** Observations and crossings without a structure export as KML for Google
    Earth or any GIS.

Every finding is marked as machine-generated and waits for the officer's decision. The tool assists the reviewer.
It does not approve or reject a DPR.

## 4. Methodology

1. **Read.** PDFs are read with their text layer: words, tables, the bounding box of each row and the caption above
   each table. Workbooks are read cell by cell, with cell references and formula errors. Drawing volumes too large or too
   damaged for the table reader are read as words with their place on the sheet; the structure boxes of plan and
   profile sheets and the title blocks of GADs become structure records. Slide decks (the PATSC presentation) are
   read slide by slide, with their tables. The alignment is read from KML or KMZ.
2. **Classify.** Each file is classified (Main Report, Schedule A to D, estimate, curve report, drawings, and so on)
   from its name and text.
3. **Extract.** Table headers are mapped to roles (chainage, span, radius, quantity, rate, amount) through an
   editable vocabulary. Each table becomes typed records. Each value keeps its source: file, page, table, row, cell.
   Stated parameters (length, lanes, design speed, crust thickness) are read from the narrative by pattern.
4. **Check.** The engine runs 83 deterministic checks, nine of them against the ground. They include comparing the
   proposed formation with the right of way, finding gaps and overlaps in the land schedule, recomputing acquisition
   areas, and finding forest land, protected areas and water bodies the alignment crosses that the DPR does not
   address. Rules for code limits live in a YAML rule pack, each with its clause and a status that says whether the
   clause was cross-checked.
5. **Locate.** The alignment is projected to metres. Each map feature that crosses it gets a chainage. Each crossing
   is matched to the structures in the DPR within a tolerance. The engine estimates how much forest land the
   corridor covers, checks for wildlife clearance discussion within 1 km of a protected area and looks for a
   bridge or culvert wherever the road crosses more than 30 m of a water body.
6. **Report.** Observations get stable identifiers, so a later submission can be compared with an earlier one.

### Where AI is used, and where it is not

A wrong observation costs the officer time and costs the tool its credibility. So the findings are computed, not
generated: every number in an observation is read from the document or recomputed from it. Document intelligence
does the reading (layout analysis, table structure, header understanding, document classification). A language
model is optional and limited to language: wording an observation for the letter, translating it, reading it
aloud, taking dictation, reading scanned pages, and turning a question into a read-only graph query. Each output
is guarded: a wording or translation is rejected if its numbers differ from the facts, a query that is not
read-only is refused and runs in a read-only transaction, and an answer keeps only numbers from the rows. The
system runs fully without any of it, on an air-gapped machine.

## 5. Technology stack

| Layer | Choice | Reason |
|---|---|---|
| Engine | Python 3.11, pdfplumber, openpyxl | Reads text-layer PDFs and workbooks with positions. No GPU. |
| Rules | YAML packs, sandboxed expression evaluator | An engineer can read and edit a rule. A new circular is a data change. |
| Geometry | Local metric projection, grid index and Shapely | Measures crossings, polygon spans and distances offline on a cached ground layer. |
| Ground data | A plain file per project; optional fetch from an Overpass server | Any source can fill the file: open map data, Survey of India, GatiShakti layers. |
| Service | FastAPI, SQLite | One process, one file. Moves to PostgreSQL without a change of design. |
| Workbench | React, TypeScript, Tailwind, shadcn/ui | Served by the same process. |
| Review graph | Neo4j 2025 (Cypher), Neo4j Visualization Library | Findings, documents, checks, clauses, structures, crossings and consultants as one graph: questions across reviews and projects. A projection of the store, rebuilt at any time. |
| Indian languages | Sarvam AI: Mayura (translation), Bulbul (speech), Saaras (dictation), Sarvam Vision (scanned pages), Sarvam-105B (wording and questions) | Made for Indian languages; every output checked for numbers. Off by default. |
| Hosting | Docker; Render Blueprint (web service with disk, private Neo4j service) | One step to deploy; runs the same on one machine with Compose. |
| Outputs | XLSX register, DOCX letter, JSON | The formats a project office already uses. |

## 6. Intended application

- **NHAI project and technical divisions.** First-pass review of every DPR and every resubmission, in minutes, with
  full coverage of the arithmetic and cross-document checks.
- **DPR consultants.** A self-check before submission. Errors fixed before submission never reach the officer.
- **Authority's Engineers and Independent Engineers.** The same checks on change-of-scope proposals and revised
  schedules.
- **Other road agencies.** State PWDs, NHIDCL, BRO and PMGSY agencies use the same IRC family of codes. A rule pack
  per agency covers the differences.

## 7. Against the evaluation criteria

**Innovation.** Ground-truth validation of the DPR against map features is not done by the manual process or by
document-comparison tools. The coverage statement makes the limits of the automated review visible. Stable
observation identifiers make resubmission review a diff.

**Feasibility.** A working prototype is in this repository. Across four synthetic DPR packages with 64 seeded errors each,
it detects all 256 and raises nothing on the clean packages. Each review takes about a second
([BENCHMARK.md](BENCHMARK.md)). It also reviews the sample DPR that NHAI provided end to end: all 15 files, about
650 PDF pages, 39 slides and 84 worksheets in under two minutes ([TECHNICAL.md](TECHNICAL.md), section 3). It needs no GPU, no
licence fee and no internet connection.

**Scalability and sustainability.** Rules, vocabulary and completeness lists are data files under version control.
The engine is stateless per review. Integration points with Data Lake, Bhoomirashi, PM GatiShakti and the
e-Office flow are named in [PRODUCT_PLAN.md](PRODUCT_PLAN.md).

**Presentation and documentation.** Concept note, technical documentation, benchmark, research notes, sample
outputs and source code are in the repository.

## 8. Limits, stated plainly

- The benchmark uses synthetic documents. Accuracy on real DPRs must be measured on findings that an officer
  confirms or rejects. The prototype was calibrated on the sample DPR that NHAI provides. That material, and
  every finding on it, stays out of this repository because the notice forbids sharing it.
- Scanned pages without a text layer are reported as unread. OCR is the next step.
- Drawings are read for their text: the structure boxes and GAD title blocks are read, but the lines of a drawing
  (the plan and profile geometry itself) are not interpreted. Some boxes on a crowded sheet are missed, so a
  structure that seems absent from the drawings is not reported.
- Open map data can be out of date or incomplete. A ground observation is a prompt to verify on site or on the
  survey drawings.
- Several clause numbers in the rule pack are marked "to verify" and must be confirmed against the printed codes
  before use in a formal letter.
