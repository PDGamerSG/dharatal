# Product plan

## The idea in one paragraph

Dharatal reads a DPR submission (schedules, reports, estimate workbooks, alignment file) and tests every claim three ways: against the rest of the DPR, against the codes, and against the ground. Each finding is an observation with its evidence, the requirement it relies upon, a severity and a suggested action. The officer accepts, rejects or refers each one. Nothing is decided by the machine.

## Who uses it

| User | When | What they get |
|---|---|---|
| NHAI reviewing officer (PIU, RO, technical division) | A draft or final DPR arrives | A ranked observation register in minutes, with the page behind every finding one click away |
| Appraisal committee | Before the appraisal meeting | The approval blockers (Critical observations) and what changed since the last revision |
| DPR consultant | Before submission | The same checks as a self-check, so that errors are corrected before the Authority sees them |
| Other road authorities (MoRTH, NHIDCL, state PWDs and road corporations) | Their own DPR appraisal | The same engine with their own rule pack |
| Bidders and lenders' engineers | Due diligence on a project put to tender | An independent check of schedules and quantities before they price the risk |

The consultant-side use matters for adoption. A tool that only the reviewer holds finds errors after they are made. A tool that both sides hold stops them from being submitted. The Authority can require the self-check report with each submission.

## What is in the product

### Built in this prototype

The engine has 83 checks, including nine against the ground.

1. **Reader.** PDF text and tables with their position on the page, including headings over many rows and tables that continue over pages; Excel workbooks with cell addresses, formulas, formula-error cells and hidden sheets; KML and KMZ alignments with their chainage labels. Documents are classified (Schedule A to D, Main Report, estimate, curve report and others).
2. **Records with provenance.** Tables become typed records: structures, cross-section stretches, right of way, acquisition areas, junctions, facilities, BOQ items, curves, gradients, pavement layers, counts. Each value keeps its document, page, table, row and position. Column headings are mapped through an editable vocabulary file.
3. **Checks against the DPR itself (19).** Stretch arithmetic and continuity, totals, quantity x rate, duplicates, span arithmetic, workbook errors, chainage limits and sequence, parameter conflicts, structure reconciliation across documents, count against list, cross-section lengths, foreign highway numbers. Workbook formula audit: typed totals, short sums, label and formula percentages, hidden sheets, typed amounts. Existing and design chainage are told apart and converted.
4. **Checks against the codes (24 rules).** A YAML rule pack. Each rule has an expression, a severity, the clause it relies upon and a verification status. Rules run in a sandboxed evaluator.
5. **Checks against the ground (7).** Watercourse crossings without a cross-drainage structure, railway crossings without an ROB or RUB, classified-road crossings without a junction or grade separator, and alignment length against stated length. The engine also checks forest clearance disclosures and diversion area, wildlife clearance discussion at or within 1 km of protected areas, and structures at water body crossings longer than 30 m.
6. **Completeness (5).** Required volumes, Main Report chapters, blank or undecided schedule cells, placeholder text, and pages that could not be read by machine.
7. **Coverage statement.** Every check reports how many items it examined, not only what it flagged. Pages without a text layer are listed for manual review. This answers the notice's point that review today is sample-based: the tool states exactly what it did and did not examine.
8. **Review workbench.** Observation list with filters, evidence viewer that shows the source page with the row highlighted, corridor view by chainage, officer decisions with mandatory remark on rejection, decision log.
9. **Revision comparison.** On resubmission: which observations are resolved, which persist, which are new. Officer decisions carry forward.
10. **Exports.** Observation register (Excel), observation letter with a column for the consultant's reply (Word), observations on the map (KML), full result (JSON).
11. **Optional language-model wording.** Rewrites one finding as letter prose. The wording is discarded if it contains any number that is not in the finding. Off by default; works with a model hosted inside the Authority's network.
12. **Seeded-error benchmark.** A generator writes a consistent synthetic DPR and a copy with 64 known errors. Across four seeds, all 256 are detected with evidence in the right document and the clean packages raise no findings.
13. **Quantity take-off (4).** Pavement layer quantities against the pavement design, against each other, against the prime coat and against the road's length and lanes, per abstract.
14. **Cost of an omission.** Crossings without a structure priced at the DPR's own rates.
15. **Indian languages (Sarvam AI).** Findings in ten Indian languages, read-out, dictated remarks, bilingual letter, note and site sheet; numbers guarded.
16. **Scanned pages (Sarvam Vision).** OCR of pages without a text layer; their tables join the checks.
17. **Review graph (Neo4j).** Findings carried over, checks failing across projects and consultants, structure traces, a network view, and questions in plain words turned into read-only Cypher.
18. **Officer agreement.** Precision of each check as officers judge it, with their rejection remarks.
19. **Consultant's replies.** Returned registers read back; claims of compliance checked against the resubmission.
20. **Note for approval and site verification sheet.** One page for the approving officer; a field sheet for ground findings.
21. **Tamper-evident decision log.** Hash chain over every decision, verified on the project page.
22. **Deployment.** Docker image, Render Blueprint with a private Neo4j service, Compose file, password sign-in, a services page that tests each connection, and end-to-end tests in CI.
23. **Land and right of way (4).** Compare formation width with the proposed ROW, find missing or overlapping stretches, check acquisition areas and totals, and flag four-lane widths below the manual's minimum for review. With the three clearance checks the total is 58. The traffic checks (count duration, design msa, lane distribution, PCU totals, lanes against design-year traffic, the IRC:37 floors for growth rate and subgrade CBR), EIRR, flood clearance, six-lane width of new bridges, pipe diameter, crest sight distance, spacing of grade changes, grade separation at NH and SH crossings, median opening spacing and length, access of village roads, pedestrian crossings near schools and hospitals and the environmental clearance trigger, and four more rule-pack rules (superelevation on flat curves, paved shoulder width, WMM and GSB thickness), make it 83.
24. **Proof page.** The seeded-error benchmark runs on the server; every check is listed with its clause and its score on planted errors.
25. **Issued letter.** A numbered letter with addressee, subject and signature block; its SHA-256 goes into the hash-chained log.
26. **Effect on the estimate.** Arithmetic errors in the BOQ carry the rupees by which they move the estimate; the header and the note add them up.
27. **KML export and keyboard triage.** Observations on the map for Google Earth; j/k/a/f/r/u keys on the observation list.
28. **Custom domain.** The workbench is served at dharatal.pallabdas.me from the Render Blueprint.
29. **Drawings and slide decks.** The structure boxes of plan and profile sheets and the title blocks of GADs are read into the structure lists, including from drawing volumes read as text only, and compared with the schedules (XD-02, XD-03). The PATSC slide deck is read with its tables. Every file of the hackathon sample is now read.

### Next, in order

1. **Calibration on more real DPRs.** The engine runs end to end on the hackathon sample, and officer agreement per check is now measured from the decision log. Next: DPRs from other consultants.
2. **Drawings.** Structure boxes and GAD title blocks are read from the text of a sheet; next, a layout model for the boxes the text order breaks up, levels and gradients from the profile band, and scanned drawing sheets.
3. **Elevation data.** Terrain classification and gradient plausibility from a digital elevation model along the alignment.
4. **Authoritative layers.** Replace open map data with PM GatiShakti layers (drainage, railways, forest and protected-area boundaries, utilities).
5. **Rule pack growth.** Six-lane manual, expressway manual, hill roads, bridge codes, MoRTH circulars. Rules are now dated (in force from their code edition or explicit dates, against the DPR's date); next, enter the circulars.
6. **Quantity take-off.** Pavement quantities are checked; next, earthwork from cross-section lengths and levels.
7. **Rates.** Compare BOQ rates with the applicable Schedule of Rates.
8. **Integration.** Submit and return observations through Data Lake; single sign-on; role-based access.

## How it fits NHAI's systems

| System | Integration |
|---|---|
| Data Lake 3.0 | DPR submission triggers a review. Observations return as a structured register. Consultant replies and officer decisions are stored against the same observation ids. |
| PM GatiShakti (BISAG-N) | Ground layer provider. The checks read a plain feature list, so the source can change without changing the checks. |
| Parivesh | Forest and wildlife boundaries, to check that the DPR lists every clearance the alignment needs. |
| Bhoomirashi | Land acquisition extents against the Right of Way in the schedules. |
| Infracon | Consultant identity, for consultant-wise error statistics that support the existing consultant rating. |

Nothing in the prototype calls these systems. The interfaces are designed so that it can.

## Impact

- **Exhaustive instead of sampled.** Every row of every table is examined. On the synthetic package the engine examines about 1,700 items in under a second.
- **Consistent.** The same DPR gets the same observations whoever reviews it.
- **Traceable.** Each observation carries its evidence and its requirement, and the officer's decision is logged.
- **Earlier.** An omitted cross-drainage structure costs a schedule row at DPR stage. At construction stage it costs a change of scope.

The plan does not claim a figure for time or money saved. That needs a pilot on real DPRs with officer-confirmed findings.

## Scalability and sustainability

- **Runs anywhere.** One Python service and a static web app. SQLite in the prototype; any SQL database in production. No GPU. No external service is needed for the checks.
- **Data stays inside.** The ground layer is a file. The language model is optional and can be local.
- **Maintained by engineers, not programmers.** Code limits, required volumes, header vocabulary and parameter patterns are YAML files.
- **Scales by project.** A review is independent of other reviews, so reviews run in parallel.
- **Multi-authority.** A rule pack per authority and per manual.

## Risks and limits

| Risk | Response |
|---|---|
| Real DPR tables vary more than the synthetic ones | Vocabulary files; unrecognised tables are counted and shown; calibration on the sample is the first next step |
| Open map data is incomplete or wrong | Ground findings say "verify on site", carry lower confidence, and link to the map feature; authoritative layers replace it in production |
| Code limits written from memory could be wrong | Every rule shows its verification status; the pack must be verified against licensed codes before use |
| Officers distrust machine findings | Evidence is one click away; passes are shown as well as failures; rejection with remark is recorded and can tune the checks |
| Scanned drawings are not read | Declared in the coverage statement as pages for manual review |
