# Technical documentation

This document covers the solution architecture, the validation logic, the accuracy assessment, the limitations
and the path for further development.

## 1. Architecture

```
 Submission folder or upload
 (PDF, XLSX, KML/KMZ, zip)
            |
            v
 +---------------------+     +-------------------------+
 | ingest              |     | packs (YAML, editable)  |
 |  pdf, xlsx, kml     |     |  synonyms    headers    |
 |  classify document  |     |  parameters  patterns   |
 +---------------------+     |  irc_nh_core rules      |
            |                |  completeness volumes   |
            v                +-------------------------+
 +---------------------+                 |
 | extract             |<----------------+
 |  tables  -> records |
 |  text    -> params  |      +------------------------+
 +---------------------+      | geo                    |
            |                 |  alignment, chainage   |
            v                 |  ground layer (file)   |
 +---------------------+      |  crossings             |
 | checks              |<-----+------------------------+
 |  arithmetic   AR    |
 |  cross-doc    XD    |
 |  code         rules |
 |  completeness CP    |
 |  ground       GT    |
 +---------------------+
            |
            v
 Review result (JSON): observations, coverage, checks run,
 entities, crossings, alignment, completeness matrix
            |
   +--------+---------+----------------+
   v                  v                v
 CLI             HTTP API          exports
 dharatal        FastAPI           register.xlsx
                 SQLite store      letter.docx
                    |
                    v
              Web workbench (React)
```

One Python package, `engine/dharatal`, holds the engine, the API and the command line. The workbench in `web/`
is a static build that the API serves. There is no other service.

### Modules

| Module | Role |
|---|---|
| `ingest/pdf.py` | Words, tables, row bounding boxes and captions from text-layer PDFs. Merges multi-row headers and tables that continue on the next page. Lists pages with no text. |
| `ingest/xlsx.py` | Sheets as tables with cell references. Finds the header row. Records formula error cells. |
| `ingest/classify.py` | Assigns a document kind from the file name and the first pages. |
| `extract/lexicon.py` | Loads the header vocabulary. Maps a header to a role and a structure name to a type. |
| `extract/tables.py` | Infers what a table lists (BOQ, curves, gradients, structures, segments, junctions, facilities) and turns rows into records. |
| `extract/narrative.py` | Reads stated parameters and counts from prose, outside tables. |
| `checks/*` | The checks. Each registers a run with the number of items it examined. |
| `geo/alignment.py` | Reads KML and KMZ, stitches segments, projects to metres, locates a point at a chainage. |
| `geo/ground.py` | Ground features, a grid index, segment intersection, crossings with chainage. |
| `pipeline.py` | Runs the stages and assembles the result. |
| `store.py` | Projects, reviews by revision, officer decisions and the decision log (SQLite). |
| `api/app.py` | HTTP API, page images, exports, the static workbench. |
| `export/` | Observation register (XLSX) and observation letter (DOCX). |
| `llm.py` | Optional wording of an observation, with a number guard. |
| `synth/`, `benchmark.py` | Synthetic DPR generator with an answer key, and the scoring. |

### Data model

A **record** is one row of one table, typed, with the source of every attribute:

```
Record(kind="structure", doc_id="schedule_b", attrs={type, chainage, span, length, width, ...},
       sources={attr: Source(doc, page, table, row, cell, bbox, caption)})
```

An **observation** is what the officer reads:

```
id            stable fingerprint of (check, subject, key values)
check_id      for example AR-04, XD-03, STR-01, GT-01
category      arithmetic | cross_document | code | completeness | ground
severity      critical | major | minor | advisory
title, detail plain sentences with the values
evidence[]    document, page, sheet, cell, table, row, bounding box, caption, value
              or, for the ground: latitude, longitude, feature id, link
requirement   reference, text, basis, status (cross_checked | to_verify | n/a)
action        suggested compliance action
chainage      where on the road, when known
confidence    lower when an input was assumed
status        pending_review until the officer decides
```

The identifier does not depend on wording or order. The same defect in a later submission gets the same
identifier, which is what makes revision comparison and carried-over decisions work.

## 2. Validation logic

Forty checks: 8 arithmetic, 6 cross-document, 17 code rules, 5 completeness, 4 ground. Each
check reports how many items it examined and how many it flagged.

### Arithmetic (the DPR against its own numbers)

| Id | Check | Method |
|---|---|---|
| AR-01 | Segment length equals end minus start chainage | Recompute; tolerance 1 m. |
| AR-02 | Stretches are continuous | Sort by start chainage; report gaps and overlaps. |
| AR-03 | Printed totals equal the sum of the rows | Sum each numeric column; compare with the total row. |
| AR-04 | BOQ amount equals quantity x rate | Recompute each row; absolute and relative tolerance. |
| AR-05 | No item or structure is listed twice | Same item number, or same type at the same chainage. |
| AR-06 | Structure length equals spans x span length | Parse "3 x 25.0"; compare with the stated length. |
| AR-07 | Workbooks have no formula error cells | `#REF!`, `#DIV/0!`, `#VALUE!` and the like. |
| AR-08 | Chainages are inside the project limits and in order | Against the stated start and end. |

### Cross-document (one volume against another)

| Id | Check | Method |
|---|---|---|
| XD-01 | Key parameters have one value across the DPR | Length, design speed, lanes, carriageway width, crust thicknesses. The value most documents agree on is the reference. |
| XD-02 | Every structure appears in every structure list | Structures are linked across documents by type family and chainage (60 m). A structure in one list and not in another is reported with the list it is missing from. |
| XD-03 | A linked structure has the same particulars | Type, span arrangement, length, width, clearances. |
| XD-04 | Stated counts equal the number of items listed | "9 minor bridges" against the rows of the minor bridge table. |
| XD-05 | Cross-section lengths agree | Typical cross-section stretches against each other and the project length. |
| XD-07 | No other highway's number is left in the text | A sign of text copied from another DPR. |

A structure found within 300 m but beyond 60 m is reported as a chainage shift, not as two missing structures.

### Code compliance (the DPR against the rule pack)

Rules are data. One rule:

```yaml
- id: GEO-01
  title: Horizontal curve radius below the absolute minimum
  target: curve
  need: [radius]
  applies: {terrain: [plain_rolling]}
  test: "radius >= 250"
  severity: critical
  message: "Radius {radius} m at {chainage} is below the absolute minimum of 250 m ..."
  clause: {code: "IRC:SP:84-2019", ref: "Table 2.6", text: "Minimum radius of horizontal curves ..."}
  status: cross_checked
  action: "Redesign the curve to at least 250 m radius ..."
```

- `target` names the record kind; `need` lists the attributes a record must have to be tested.
- `applies` limits the rule by terrain or lane configuration. A rule that does not apply is listed as skipped.
- `test` is an arithmetic and comparison expression. It is parsed to a syntax tree and evaluated by a small
  evaluator that allows numbers, names, arithmetic, comparisons, boolean operators and a short list of functions.
  It cannot call, import or read anything.
- `status` is `cross_checked` when the clause number and value were confirmed in more than one source, and
  `to_verify` otherwise. The status travels with every observation, into the register and the letter.

The starter pack `irc_nh_core.yaml` has 17 rules: horizontal curve radius, superelevation, curve design speed,
gradients, underpass clearances, bridge and culvert classification by length, project design speed, two-lane
carriageway width and pavement design life. The workbench shows the pack on the Rule pack page.

### Completeness

| Id | Check |
|---|---|
| CP-01 | All required volumes are in the submission. A chapter in the Main Report counts when no separate volume is filed. |
| CP-02 | The Main Report has the expected chapters. |
| CP-03 | Schedule tables have no blank or "to be decided" cells. |
| CP-04 | No placeholder or broken-reference text is left ("Error! Reference source not found", "XX", "TBD"). |
| CP-05 | Pages that could not be read by machine are declared. |

### Ground (the DPR against the site)

1. The alignment is read from KML or KMZ and projected to a local metric plane.
2. The ground layer is a file, `ground_layer.json`, with waterways, railways and roads as polylines. It can be
   prepared from any source. The engine can also fetch it from an Overpass server when one is configured.
3. Every ground polyline is intersected with the alignment. Each crossing gets a chainage.
4. Each crossing is matched to the structures the DPR proposes:

| Id | Crossing | Expected in the DPR | Tolerance |
|---|---|---|---|
| GT-01 | River, canal | Bridge | 150 m |
| GT-01 | Stream, drain | Bridge or culvert | 100 m |
| GT-02 | Railway | ROB or RUB | 200 m |
| GT-03 | Motorway, trunk, primary or secondary road | Junction, interchange, underpass or overpass | 150 m |
| GT-04 | Whole alignment | Stated length within 0.5% of the alignment length | |

Minor roads are listed as "not checked", not as passed. A crossing with no match raises an observation with
the coordinates, the feature identifier and the nearest structure the DPR does list.

### The optional language model

`llm.py` can ask an OpenAI-compatible endpoint to word an observation for the letter. The model receives only
the facts of the observation. Its answer is rejected if it contains a number that is not among those facts.
Without configuration the feature is off and nothing else changes. No check depends on it.

## 3. Performance and accuracy assessment

### Method

`dharatal synth` writes a consistent DPR package from one design: Main Report, Schedules A to D, cost estimate
with BOQ, curve report and alignment. The alignment follows the open-map centre line of NH-753B (57 km), so the
ground checks run on real geometry with real rivers and roads. A second copy gets 30 known errors of 30 kinds,
and an answer key. `dharatal benchmark` reviews both and scores:

- **Detected**: an observation of the expected check exists for the seeded error.
- **Evidence located**: that observation cites the document that holds the error.
- **False alarms**: observations raised on the clean package.

### Result

| Measure | Value |
|---|---|
| Seeds | 7, 11, 23, 42 |
| Seeded errors | 120 |
| Detected | 120 (100%) |
| Evidence located | 120 |
| False alarms on the clean packages | 0 |
| Review time per package (8 files, about 370 records, about 1,400 items examined) | about 0.5 s |

The full table of seeded errors and the observations they raised is in [BENCHMARK.md](BENCHMARK.md).
The engine has 18 automated tests (units, pipeline, API, wording guard).

### What this does and does not show

It shows that each check finds what it is designed to find and stays silent on a consistent package. The
generator and the checks were written by the same hands, so the result is an upper bound. Real DPRs differ in
layout, wording and table structure. Accuracy on a real DPR has to be measured this way:

1. Run the review on the DPR.
2. An officer marks each observation accepted or rejected in the workbench. The decision log records it.
3. Precision is accepted over decided. Recall needs a DPR whose errors are known from a past manual review.

The workbench already records the decisions that this measurement needs.

## 4. Limitations

| Limitation | Effect | Mitigation in place |
|---|---|---|
| Developed on synthetic documents | Table layouts of real consultants will be missed at first | Header vocabulary and patterns are editable YAML; tables not understood are counted in the coverage statement |
| No OCR | Scanned pages are not read | Each unread page is listed (CP-05) for manual review |
| Drawings are read as text and tables only | Plan and profile geometry is not checked | The curve report and schedules carry the same values in tabular form |
| Open map data can be out of date or incomplete | A ground observation can be a false lead, and a missing map feature gives no observation | Observations say "verify on site"; the ground layer is a file and can come from an authoritative source |
| Clause numbers partly unverified | A wrong clause number in a formal letter | Status `to_verify` is shown on the observation, in the register and in the letter |
| Linking by chainage | Two structures of one family within 60 m can be confused | Tolerances are parameters; a shift is reported as a shift |
| Single-process store | Not sized for many concurrent users | The store is behind one class; a server database replaces it |
| No authentication in the prototype | Must run on a trusted network | The API is stateless per request and ready for a gateway or single sign-on in front |

## 5. Further development

In order of value to a reviewing officer:

1. **Calibration on real DPRs.** Run on the hackathon sample and on past DPRs with known review comments. Extend
   the header vocabulary and measure precision from officer decisions.
2. **OCR and layout models** for scanned volumes and stamped drawings.
3. **Authoritative ground layers.** PM GatiShakti and BISAG-N layers, Survey of India, forest and protected-area
   boundaries, utility corridors. New ground checks: forest and wildlife clearance stretches, built-up area and
   service roads, existing right of way against Bhoomirashi land records.
4. **Rate checks.** BOQ rates against the Schedule of Rates and the MoRTH Standard Data Book.
5. **Quantity checks from geometry.** Earthwork and pavement quantities recomputed from the alignment, the
   cross-sections and the crust.
6. **Wider rule packs.** IRC:SP:73 (two-lane), IRC:SP:87 (six-lane), expressway manual, IRC:6 and IRC:112 for
   structures, road-safety audit items, circulars with effective dates.
7. **Drawing intelligence.** Read chainage, levels and structure marks from plan and profile sheets and compare
   them with the schedules.
8. **Integration.** Pull submissions from and push observations to the Authority's document flow; single sign-on;
   project master data from Data Lake.
9. **Learning from decisions.** Rejected observations tune tolerances and vocabulary per consultant template.

## 6. Running it

See the [README](../README.md) for installation, the command line and the workbench.

| Setting | Meaning | Default |
|---|---|---|
| `DHARATAL_DATA_DIR` | Where projects, submissions and the database are kept | `data/` in the repository |
| `DHARATAL_WEB_DIR` | The built workbench | `web/dist` |
| `DHARATAL_GROUND` | `online` lets the engine fetch a ground layer | off |
| `DHARATAL_OVERPASS_URL` | The Overpass server to fetch from | none |
| `DHARATAL_LLM_URL`, `DHARATAL_LLM_KEY`, `DHARATAL_LLM_MODEL` | Optional wording model, OpenAI-compatible | none |
| `DHARATAL_CORS` | Origins allowed to call the API | the local dev server |
