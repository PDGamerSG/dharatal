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
 |  pdf, xlsx, pptx,   |
 |  kml               |     |  synonyms    headers    |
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
 | frames              |      +------------------------+
 |  existing chainage  |                 |
 |  design chainage    |                 |
 +---------------------+                 |
            |                            |
            v                            |
 +---------------------+                 |
 | checks              |<----------------+
 |  arithmetic   AR    |
 |  workbook     WB    |
 |  cross-doc    XD    |
 |  land and ROW LA    |
 |  code         rules |
 |  completeness CP    |
 |  ground       GT    |
 +---------------------+
            |
            v
 Review result (JSON): observations, coverage, checks run,
 entities, crossings, clearances, alignment, ground, completeness matrix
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
is a static build that the API serves. The checks need no other service. Optional services add features: Sarvam AI
(languages, scanned pages, wording, questions) and Neo4j (the review graph). Each is off until configured, and a
failure in either never stops a review.

### Modules

| Module | Role |
|---|---|
| `ingest/pdf.py` | Words, tables, row bounding boxes and captions from text-layer PDFs. Joins tables that continue on the next page; a table with its own caption or numbered heading starts a new table. Lists pages with no text. |
| `ingest/xlsx.py` | Sheets as tables with cell references. Reads each cell twice, as a value and as a formula. Records formula error cells and hidden sheets. |
| `ingest/grid.py` | One table normaliser for PDF and Excel. Resolves merged cells, joins headings printed over several rows (up to 12), drops column-number rows and repeated heading text. |
| `ingest/__init__.py` | Chooses the reader. A PDF above a size limit (60 MB by default), or one the table reader cannot parse, is read as text only with pdfium, keeping each word and its box, and the result says that its tables were not read. |
| `ingest/pptx.py` | Slide decks (the PATSC presentation): each slide becomes a page, each text run a word placed at its shape, each table a table captioned by the label printed above it. Standard library only. |
| `ingest/classify.py` | Assigns a document kind from the file name and the first pages. |
| `extract/lexicon.py` | Loads the header vocabulary. Maps a header to a role and a structure name to a type. |
| `extract/tables.py` | Infers what a table lists (BOQ, horizontal and vertical curves, gradients, structures, segments, ROW and land statements, junctions, facilities, counts) and turns rows into records. Decides from the headings whether a table uses the existing or the design chainage. |
| `frames.py` | Builds the conversion between existing and design chainage from every row that prints both. |
| `extract/narrative.py` | Reads stated parameters and counts from prose, outside tables. |
| `extract/drawings.py` | Reads the structure boxes of plan and profile sheets and the title blocks of GADs into structure records, with the sheet and the place on it. |
| `checks/*` | The checks. Each registers a run with the number of items it examined. |
| `geo/alignment.py` | Reads KML and KMZ, stitches segments, projects to metres, locates a point at a chainage. Reads chainage labels placed along the line and fits the start chainage and the direction to them. |
| `geo/ground.py` | Ground features, a grid index, segment intersection, crossings with chainage. Builds the request to a map server as a coarse box, so that the alignment stays on the machine. |
| `geo/areas.py` | Shapely spatial index, chainage spans inside polygons, nearest approach and corridor area estimates. |
| `checks/clearances.py` | Forest and wildlife disclosures, forest diversion area and structures at water bodies. |
| `pipeline.py` | Runs the stages and assembles the result. |
| `store.py` | Projects, reviews by revision, officer decisions and the decision log (SQLite). |
| `api/app.py` | HTTP API, page images, exports, the static workbench. |
| `export/` | Observation register (XLSX) and observation letter (DOCX). |
| `llm.py` | Optional wording of an observation, with a number guard. |
| `synth/`, `benchmark.py` | Synthetic DPR generator with an answer key, and the scoring. |
| `checks/quantity.py` | Pavement quantity take-off against the pavement design, per abstract. |
| `costing.py` | Cost of an omitted structure at the DPR's own rates. |
| `replies.py` | The consultant's replies from a returned register, and whether the resubmission bears them out. |
| `lang.py` | Translation, read-out and dictation through Sarvam AI, with the number guard. |
| `ocr.py` | Scanned pages through Sarvam Vision; Markdown tables into the table normaliser. |
| `graph.py`, `ask.py` | Neo4j review graph; suggested and free questions as read-only Cypher. |
| `export/note.py`, `export/site.py` | Note for approval; site verification sheet. |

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

The 83 checks cover arithmetic (8), workbooks (5), quantity take-off (4), cross-document comparisons (6),
land and right of way (4), code rules (24), the vertical profile (2), median openings (2), access control (1), traffic (7), economic viability (3),
bridge width (1), hydrology (1), environmental clearance (1), completeness (5) and ground features (9). Each check reports
how many items it examined and how many it flagged.

A check applies a rule to a table only where the table shows that the rule holds there. Three examples: the
length rule (AR-01) runs on a table when most of its rows satisfy it; the continuity rule (AR-02) runs on a
table that covers at least 85% of its own extent; a blank cell (CP-03) counts only in a column that is filled
in at least 80% of the rows. This keeps a check silent on a table that only looks like the kind it tests.

### Existing and design chainage

An upgradation DPR measures the road twice: by the existing chainage (the kilometre stones) and by the design
chainage of the new centre line. The two differ wherever the road is realigned. Each record carries the frame
its table uses, taken from the column headings, the document kind and the cell text. Rows that print both
chainages, and the two extents of the project, give a piecewise-linear conversion with a stated uncertainty.
Structures are compared in the frame of their scope (existing or proposed). A position that had to be converted
is marked inexact: the match allows for the uncertainty, and no chainage-shift observation is raised from it.

### Arithmetic (the DPR against its own numbers)

| Id | Check | Method |
|---|---|---|
| AR-01 | Segment length equals end minus start chainage | Recompute; tolerance 1 m. Only in tables where most rows follow the rule. |
| AR-02 | Stretches are continuous | Sort by start chainage; report gaps and overlaps. Only in tables that cover their extent. |
| AR-03 | Printed totals equal the sum of the rows | Sum each numeric column; compare with the total row. A total that is a formula, a sum of sub-totals or a sum of two columns is accepted. |
| AR-04 | BOQ amount equals quantity x rate | Recompute each row; absolute and relative tolerance. |
| AR-05 | No item or structure is listed twice | Same item number in one sheet, or same type at the same chainage on the same side. |
| AR-06 | Structure length equals spans x span length | Parse "3 x 25.0" and mixed arrangements such as "2 x 20 + 1 x 30"; compare with the stated length. |
| AR-07 | Workbooks have no formula error cells | `#REF!`, `#DIV/0!`, `#VALUE!` and the like. |
| AR-08 | Chainages are inside the project limits and in order | Against the extent in the same frame. One row out of place is reported; a list that starts again is not. |

### Workbook (the estimate against its own formulas)

The estimate is read as values and as formulas. A printed copy shows only the values, so these defects are
invisible to a reviewer who works from the PDF.

| Id | Check | Method |
|---|---|---|
| WB-01 | Totals are formulas | A total typed as a number in a column where the other totals are formulas. |
| WB-02 | A sum covers its column | `SUM(C2:C40)` that stops short of typed values below row 40 in the same column. |
| WB-03 | A percentage in a label equals the one in the formula | "Contingencies @ 3%" against `=C7*5%`. |
| WB-04 | Hidden sheets are declared | Hidden sheets are listed. The observation is more severe when visible formulas read from them. |
| WB-05 | Abstract amounts are linked | An amount typed into the abstract of cost while most amounts are links to a sub-estimate. |

### Quantity take-off (the BOQ against the pavement design)

A pavement layer's volume is its area times its thickness. The BOQ quantity of each layer, divided by its design
thickness, gives the area the layer covers; over the project length, the paved width. Quantity x rate still holds
when a take-off is wrong, so these errors do not show in the amount column. The coverage tab shows the table.

Real estimates split the pavement over several abstracts (main carriageway, service roads, junctions), and a DPR
can carry several pavement designs. BOQ items are grouped by abstract, and each group is read with the pavement
composition table that covers most of its layers, preferring the pavement design report. Where another table
covers as many layers with other thicknesses, the findings say so and carry a lower severity and confidence.
A layer item without a unit column is taken as cubic metres (MoRTH measures these layers by volume) unless its
description names another unit.

| Id | Check | Method |
|---|---|---|
| QT-01 | BOQ layer thickness equals the pavement design | The thickness in the BOQ description ("WMM, 250 mm thick") against the pavement composition. Layers are matched by family (BC, SDBC, DBM, BM, WMM, CTB, GSB, CTSB). |
| QT-02 | Layer quantities imply one paved area | Bituminous layers of one abstract cover the same area: minor beyond 10%, major beyond 20%. A lower layer that covers over 20% less than the layer it carries is advisory (the existing base may be retained). |
| QT-03 | Prime coat area equals the base it seals | Prime coat (sqm) against the area implied by the WMM or CTB quantity (10%). |
| QT-04 | Pavement quantity fits the length and lanes | Paved width implied by each bituminous layer of the largest abstract over the project length, against the range for the lane configuration (four lanes: 14 m to 27 m). |

Items for dismantling, scarifying, profile correction, overlays, repairs, footpaths, separators, medians, kerbs and
drains are not taken as pavement of the carriageway.

### Cross-document (one volume against another)

| Id | Check | Method |
|---|---|---|
| XD-01 | Key parameters have one value across the DPR | Length, design speed, lanes, carriageway width, crust thicknesses. The value most documents agree on is the reference. A value that varies by section is flagged only when two documents share no value. A length that equals the existing or the design extent is not a conflict. |
| XD-02 | Every structure appears in every structure list | Structures are linked across documents by type family and chainage (60 m). A structure in one list and not in another is reported with the list it is missing from. A document that lists under a third of a family is a partial list and is not compared. |
| XD-03 | A linked structure has the same particulars | Type, span arrangement, length, width, clearances. |
| XD-04 | Stated counts equal the number of items listed | "9 minor bridges" against the rows of the minor bridge table. |
| XD-05 | Cross-section lengths agree | Typical cross-section stretches against each other and the project length. |
| XD-07 | No other highway's number is left in the text | A sign of text copied from another DPR. |

A structure found within 300 m but beyond 60 m is reported as a chainage shift, not as two missing structures.

The drawings and the appraisal slide deck join these comparisons as lists of their own. All drawing volumes
form one list, because a road furniture set and the plan and profile set print the same structure boxes. Both
are partial lists: a drawn structure that the schedules lack, and a particular that differs, are reported, but a
structure that seems absent from them is not (see Drawings and slide decks below).

### Land acquisition and right of way

Schedule A and land statements give the right of way (ROW) and land to acquire by stretch. Widths are in
metres. When a row gives only the existing ROW and additional width, their sum gives the proposed ROW.
The checks match stretches in design chainage. Without a ROW or land statement table, all four report why
they were skipped.

| Id | Check | Method |
|---|---|---|
| LA-01 | The proposed road fits inside the ROW | Compare each overlapping typical cross-section (TCS) with the proposed ROW. A narrower ROW is major. Cite both rows. Use a separate table or text definition only when the TCS type has one unambiguous formation width. |
| LA-02 | The ROW schedule covers the highway once | Sort each ROW table by start chainage and track the furthest end. Check gaps and overlaps, including gaps at known project limits. Ignore up to 1 m. Differences below 100 m are minor and those of 100 m or more are major. An acquisition-only statement cannot fill a ROW gap. |
| LA-03 | The acquisition areas and total agree | Multiply the stretch length in its printed frame by the additional width and divide by 10,000 for hectares. If needed, derive additional width from proposed less existing ROW, with a floor of zero. A separate statement can use a unique width for identical stretch limits. Compare the printed total with the sum of all stated row areas. A difference over 10% of either calculated value is major. |
| LA-04 | The four-lane ROW meets the manual's minimum | Advisory below 60 m unless Schedule B or D declares a ROW deviation covering the stretch or project. The deviation does not waive LA-01. Other lane counts are skipped. |

[IRC:SP:84-2019, clause 2.3, printed page 9](https://law.resource.org/pub/in/bis/irc/irc.gov.in.sp.084.2019.pdf#page=19)
gives the four-lane minimum of 60 m. [NHAI Schedule D, Annex I, section 2, item 1](https://nhai.gov.in/nhai/sites/default/files/2020/Schedules%20D_Rev_PKG%201_09.12.2022_0.pdf#page=1)
confirms the clause and value and illustrates a project-specific modification. LA-04 records the source as
`cross_checked`. A missing formation width, a width range or an unclear split between sides needs manual review.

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

The starter pack `irc_nh_core.yaml` has 24 rules: horizontal curve radius, superelevation (7% at most, and 5% on
curves flatter than the desirable minimum radius of 400 m, IRC:SP:84-2019 clause 2.9.3), curve design speed,
gradients along the profile and at vertical curves, a curve against the minimum radius of the DPR's own design
basis, underpass clearances, bridge and culvert classification by length, pipe culvert diameter, project design speed, two-lane
carriageway width, paved shoulder width of a four-lane road (2.5 m, IRC:SP:84-2019 Table 2.3; the 2014 edition
asked for 1.5 m, so the rule binds DPRs from 2019), pavement design life, and the 150 mm minimum of a wet mix
macadam base and of a granular sub-base (IRC:37-2018 clauses 8.1 and 7.2.2). The workbench shows the pack on the Rule pack page.

A rule binds a DPR only if it was in force on the DPR's date. Each rule is in force from the edition year of the
code its clause cites (`IRC:SP:84-2019` from 2019; a clause citing two codes from the earlier), or from explicit
`in_force: {from, to}` dates, which is how a MoRTH circular or a superseded edition is entered. The DPR's date is the
officer's `dpr_date` for the project, or the month and year printed on the first two pages of the Main Report
("December 2025"). A rule not in force is listed as skipped with the reason, so an older DPR is not held to a later
code. Without a date every rule applies. `GET /api/rules` gives each rule's `in_force_from` and `in_force_to`.

A rule can read `declared`: it is true for a curve or gradient inside a stretch that Schedule D or Schedule B
lists as a deviation. The radius rules do not report a curve that the DPR has already declared.

### Grade separation at National and State Highways

IRC:SP:84-2019 clause 2.13.2 requires a vehicular underpass or overpass wherever the project highway crosses a
National or State Highway. GT-08 takes each crossing of a road whose map reference is NH or SH and that the
DPR serves with a junction (GT-03 reports crossings served by nothing). If the junction type in the DPR is not
grade separated (VUP, VOP, flyover, interchange and the like) and no underpass or overpass is listed within
reach, the finding is major. A crossing within 500 m of either end is the project's terminal junction and is
left out.

### Pedestrian crossings near schools and hospitals

The map layer now carries schools, colleges and hospitals. GT-09 takes each one within 150 m of the centre line and
applies IRC:SP:84-2019 clause 2.13.4 (iv): an SVUP or foot over bridge within 200 m of it. Any underpass or
overpass in the DPR within that distance counts. A school or hospital with none is major; the position comes
from map data, so the finding asks for site verification.

### Access of village roads

IRC:SP:84-2019 clause 2.12.1 keeps access to the project highway partially controlled: National and State
Highways and Major District Roads join where they cross, and a village road or Other District Road joins only
3 km or more from the nearest intersection. JN-01 reads the junction list and reports each village or district
road junction nearer than that as minor; two village roads too close are reported once.

### Median openings

MO-01 reads the list of median openings in Schedule B and applies IRC:SP:84-2019 clause 2.14.1: openings in open
country no closer than 2 km, and in a built-up area no closer than 500 m. A pair counts as built-up only when
both openings are marked so; a closer pair is major. MO-02 reads the length of each opening against clause 2.14.4:
18 to 20 m. A longer opening is allowed only without a storage lane, and clause 2.14.3 asks for a 3.5 m shelter lane at
every opening, so any length outside 18 to 20 m is minor.

### Sight distance over a crest

GEO-11 reads the vertical curve report (intersection point, grade in, grade out, curve length). On a crest a
driver whose eye is 1.2 m above the road must see an object 0.15 m high at the stopping sight distance of
IRC:SP:84-2019 Table 2.7 (180 m at 100 km/h, 130 m at 80 km/h). The minimum curve length follows IRC:SP:23:
L = N x S^2 / 4.4 when the sight distance is shorter than the curve, and 2S - 4.4 / N when it is longer. A
shorter curve is major. Sag curves are left to the headlight criterion and are not tested.

GEO-12 applies clause 2.9.6.1, which allows no grade change within 150 m of the last one. It reads the gradient
schedule (a stretch at one grade shorter than 150 m between two changes) and the vertical curve report
(intersection points closer than 150 m). A breach is minor.

### Design traffic (the pavement against the traffic the DPR forecasts)

The pavement crust follows from the design traffic in million standard axles (msa). A DPR states the msa and,
in the traffic chapter, the inputs it came from. TR-01 reads the commercial vehicles per day in the year of
opening, the growth rate and the vehicle damage factor, and recomputes the cumulative standard axles with the
formula of IRC:37-2018 (clause 4.6): N = 365 x [(1 + r)^n - 1] / r x A x D x F, over the 20-year design
period of a National Highway, half the commercial vehicles in the design direction of a divided road, and the
lane distribution factor of clause 4.5 for the carriageway. A stated msa below 90% of the recomputed value
is major: the pavement is likely too thin. One above 125% is minor: it adds cost. TR-02 compares a stated
lane distribution factor with the one IRC:37 sets for the carriageway (0.50 for a single two-lane
carriageway; 0.75, 0.60 and 0.45 for divided roads with two, three and four lanes each way).

Two floors of IRC:37-2018 follow. TR-05: commercial traffic grows at no less than 5% a year (clause 4.2.2); a
lower rate is major, and TR-01 recomputes the design traffic at 5%. TR-06: a road with more than 450
commercial vehicles per day needs an effective subgrade CBR above 5% (clause 6.4.3); a design on a weaker
subgrade is major.

### Economic viability (EIRR)

A DPR justifies the project by its economic internal rate of return (EIRR). EC-01 reads the yearly economic
costs and benefits from the economic analysis table and finds the EIRR by bisection as the discount rate at
which the net benefits add up to zero (IRC:SP:30-2009 clause 7.6). It does the same for the three
sensitivity cases of the NHAI terms of reference (clause 6.1): costs plus 15%, benefits minus 15%, and both.
A stated base-case EIRR more than 0.5 percentage points from the recomputed one is major. A recomputed EIRR
below the 12% that clause 8.5 takes as the minimum acceptable rate is major. A missing sensitivity case is minor.

| Id | Check | Method |
|---|---|---|
| EC-02 | Economic analysis period | Count operating years after the last zero-benefit year in the annual stream. Fewer than 15 or more than 20 years is advisory for highways (IRC:SP:30-2009 clause 2.8). |
| EC-03 | Economic cost factor | Sum economic costs in zero-benefit construction years, excluding maintenance in operating years. Divide by the stated civil construction cost in Rs crore. A ratio outside 0.80–0.90 is advisory (IRC:SP:30-2009 clause 5.6). |

### Clearance above the flood level

IRC:5-2015 clause 106.8.2 sets the minimum clearance from the highest flood level (HFL) to the lowest point
of a high-level bridge deck by design discharge: 150 mm up to 0.3 cumecs, then 450, 600, 900 and 1,200 mm,
and 1,500 mm above 3,000 cumecs. HY-01 reads the discharge, HFL and soffit level of each new bridge from the
hydrology table. A soffit below the minimum for its discharge is major and is reported at the bridge's
chainage.

### Pipe culvert diameter

IRC:SP:84-2019 clause 7.7(ii) requires pipes of at least 1,200 mm diameter for new pipe culverts; existing
ones of 900 mm or more may be extended. STR-07 is a rule-pack rule. It reads the diameter from the span
column ("1 x 0.9 m dia") of every proposed pipe culvert, skips existing ones, and reports one major finding
per culvert however many documents list it.

### Traffic count, capacity, bridge width and environmental clearance

| Id | Check | Method |
|---|---|---|
| TR-07 | Traffic count duration | Read the duration of each traffic count in words or digits. A count shorter than seven days is major under IRC:37-2018 clause 4.1.3. Skip when the duration is absent. The check does not establish whether the count ran for 24 hours each day. |
| STR-08 | Six-lane width for new bridges | Use the highest stated base-year traffic as a proxy for traffic at feasibility study or bidding. Above 30,000 PCU per day, raise one major finding if no proposed bridge row or Schedule B text identifies six-lane provision (IRC:SP:84-2019 clause 7.3(ii)(c)). Skip if base traffic is absent or the trigger is met but no new bridge can be identified. A width in metres alone does not establish the lane standard. |

TR-03 reads a table with at least three vehicle-class columns and a total as a classified traffic count. For
each station, total vehicles must equal the sum of the classes, and total PCU must be within 1% of each count
times its IRC:64-1990 Table 1 factor (cars 1.0, two-wheelers 0.5, LCVs 1.5, buses and trucks 3.0, multi-axle
vehicles 4.5). A numeric column that is not a known vehicle class stops the check rather than guessing.

TR-04 reads the base-year and design-year PCU per day. A two-lane road above its design service volume is
major: 10,000 / 8,500 / 6,000 PCU per day for plain / rolling / hilly terrain (IRC:SP:73-2018 Table 2.8). A
four-lane road above the traffic at which it is to be widened to six lanes (60,000 PCU per day in plain and
rolling terrain, 30,000 in mountainous; IRC:SP:84-2019 Table 2.9 and clause 2.19) is major. A four-lane road
whose design-year traffic a two-lane road could carry is advisory.

EN-01 applies the EIA Notification 2006, item 7(f), as amended by S.O. 2559(E): expansion of a National
Highway over 100 km with more than 40 m of additional right of way on the existing alignment, or 60 m on a
bypass or realignment, needs prior environmental clearance. The length is the whole corridor's when the DPR
says the package is part of one. If the trigger is met and no readable page mentions environmental clearance,
EC, MoEF, the EIA Notification or PARIVESH, the finding is major.

### Completeness

| Id | Check |
|---|---|
| CP-01 | All required volumes are in the submission. A chapter in the Main Report counts when no separate volume is filed. |
| CP-02 | The Main Report has the expected chapters. |
| CP-03 | Schedule tables have no blank or "to be decided" cells. A blank counts only in a column that the table usually fills. |
| CP-04 | No placeholder or broken-reference text is left ("Error! Reference source not found", "XX", or a "to be decided" marker). |
| CP-05 | Pages that could not be read by machine are declared. |

### Drawings and slide decks

A plan and profile sheet prints a small table for each structure on it: existing and proposed chainage,
existing and proposed type, what is done to it (retain, dismantle, new construction, reconstruction) and the
existing and proposed span arrangement. A GAD prints the same particulars in its title block: type and
chainage in the title, span arrangement, total length, overall width and vertical clearance below it.

`extract/drawings.py` reads both from the words of the sheet. Drawing volumes are usually read as text only
(they run to hundreds of megabytes, or the table reader cannot parse them), so pdfium gives each run of text
with its box, and the reader splits the runs into words that keep their place. A box gives a proposed
structure in design chainage and, when an existing one is shown, an existing structure carrying both
chainages, as Schedule A does. Short forms printed in the boxes (P.C, B.C, MNB, MJB, VUP, LVUP, PUP, CUP) are
mapped to the structure types; other names go through the header vocabulary.

The records join the structure reconciliation as the list of the drawings:

| Finding | Check | Severity |
|---|---|---|
| A span, length, width or clearance in the drawings differs from Schedule B (or A) | XD-03 | Major |
| A chainage in the drawings differs from the schedule | XD-03 | Minor, or major for a shift beyond 60 m |
| A structure is drawn but not in Schedule B | XD-02 | Critical for a bridge or underpass, else major |

A structure in the schedule that the drawings seem to lack is not reported. On a crowded sheet the text of a
box can run into the map labels, and the reader then misses it. Reporting it would raise a false critical
finding. The same holds for the appraisal slide deck, which shows only some lists.

The slide deck (`ingest/pptx.py`) is read from the XML inside the file. Each table becomes a table whose
caption is the label printed just above it ("Major Bridges", "Minor Bridges"), so the type of each row is
known. Its bridges, junctions, counts and cost abstract feed the same checks as a PDF.

### Ground (the DPR against the site)

1. The alignment is read from KML or KMZ and projected to a local metric plane.
2. The ground layer is a file, `ground_layer.json`, with waterways, railways and roads as polylines,
   place points and optional polygons for forest, protected areas and water bodies. Older files without
   polygons still load and the three area checks report why they were skipped. The engine can also fetch it from an Overpass server when one is configured. The
   request holds a box around the alignment, rounded outward to a 0.05 degree grid (about 5 km). The alignment
   itself is not sent; features near the centre line are picked out after the answer arrives.
   When the alignment file carries chainage labels, the engine fits the start chainage and the direction of the
   line to them, so a crossing is reported at the chainage the DPR uses.
3. Every ground polyline is intersected with the alignment. Each crossing gets a chainage.
4. Each polygon is projected into the same plane. The engine clips individual alignment segments to its
   interior, excludes holes and joins consecutive intervals. A road that leaves and re-enters a site has
   separate stretches. A road that follows a boundary has no interior length.
5. The engine compares the crossings with the structure lists and the readable text of the DPR.

| Id | Crossing | Expected in the DPR | Tolerance |
|---|---|---|---|
| GT-01 | River, canal | Bridge | 150 m |
| GT-01 | Stream, drain | Bridge or culvert | 100 m |
| GT-02 | Railway | ROB or RUB | 200 m |
| GT-03 | Motorway, trunk, primary or secondary road | Junction, interchange, underpass or overpass | 150 m |
| GT-04 | Whole alignment | Stated length within 0.5% of the alignment length | |
| GT-05 | Mapped forest | Forest land, diversion or clearance discussion. Missing disclosure is major. A large difference between stated and estimated area is advisory. | Difference exceeds both 25% of the estimate and 0.01 ha |
| GT-06 | Protected area | Wildlife clearance, National Board for Wildlife or eco-sensitive zone discussion. Missing disclosure is critical inside and major nearby. | Up to 1,000 m from the centre line |
| GT-07 | Water body crossed for more than 30 m | Bridge or culvert in the lists used by GT-01. A missing structure is major. | 150 m from any part of the stretch, plus conversion uncertainty |

Minor roads are listed as "not checked", not as passed. A crossing with no match raises an observation with
the coordinates, the feature identifier and the nearest structure the DPR does list.

#### Area coverage and evidence

The ground layer stores each polygon as an exterior ring in `coords` and optional inner rings in `holes`,
all in longitude, latitude order. The Overpass reader assembles closed ways and multipolygon relations.
It recognises `landuse=forest` and `natural=wood`, `boundary=protected_area`, `boundary=national_park`
and `leisure=nature_reserve`, and `natural=water` and `landuse=reservoir`. Filtering happens locally.
A coarse box query can miss a large enclosing boundary whose members lie outside the box.

Each check counts polygons of its kind, including those outside its threshold. The result includes simplified
rings in `ground.polygons` and a `clearances` entry per relevant stretch. The entry reports the feature,
entry and exit chainages in metres, length, distance, ROW width, estimated hectares and `mentioned_in_dpr`.
For a nearby protected area both chainages mark the closest point and the length is zero. For water bodies
the boolean records a matching structure. For forest and wildlife it records a topic match across readable
pages and worksheets. It cannot establish that a particular site has approval.

GT-05 estimates hectares as length inside in metres times ROW in metres divided by 10,000. It prefers the
proposed width and assumes 60 m when the DPR gives no width. Overlapping forest stretches count once
when comparing the first stated forest area with the corridor total. The relative tolerance is configurable
as `forest_area_rel`. A narrow polygon, existing road land or a varying ROW can change the actual diversion area.

Observations cite the entry or closest point, feature identifier and map link. Missing disclosures cite a
page or sheet searched, preferring the environmental assessment. Area differences cite the printed area and
the ROW when available. The 1 km distance is a screening threshold. Statutory references remain `to_verify`
pending confirmation of the notified boundaries and applicable requirements.

### The optional language model

`llm.py` can ask an OpenAI-compatible endpoint to word an observation for the letter. The model receives only
the facts of the observation. Its answer is rejected if it contains a number that is not among those facts.
When `SARVAM_API_KEY` is set and no other endpoint is, the layer uses Sarvam's `sarvam-105b`. Without
configuration the feature is off and nothing else changes. No check depends on it.

### Indian languages (Sarvam AI)

The review is computed in English. The people who act on it often read another language first: the Official
Languages Act asks for Hindi alongside English in the Authority's correspondence, and site engineers and regional
officers work in the language of their state. `lang.py` puts an observation into ten Indian languages through
Sarvam AI, with three uses:

| Use | Sarvam API | Where |
|---|---|---|
| Observation and compliance action in a second language | Translate, `mayura:v1`, formal mode, international numerals | Observation panel; bilingual observation letter (`letter.docx?lang=hi-IN`) |
| Observation read aloud, for an officer on site | Text to speech, `bulbul:v3` | Observation panel, **Listen** |
| Officer's remark dictated instead of typed (up to 30 s) | Speech to text, `saaras:v4` | Decision form, **Dictate** |

A translation must keep the numbers. Every number of the English text (a chainage, a radius, a clause value)
must appear in the translation as often as in the English, and no other number may appear. Digits in Indian
scripts are read as their values before the comparison. A field that fails keeps its English text and is
marked. When `mayura:v1` fails the guard, `sarvam-translate:v1` is asked once more. On the live service the
guard caught both kinds of slip: in Bengali and Marathi "below 5.5 m" came back as "below 5 m", and a Tamil
translation repeated a phrase dozens of times. Accepted translations are cached in the store, so a letter in Hindi costs one call per sentence once.
The English text governs, and the letter says so.

The layer is off unless `SARVAM_API_KEY` is set. `DHARATAL_SARVAM_URL` points it at another host, such as a
proxy inside the Authority's network. Text sent for translation is the observation, not the DPR.

### The review graph (Neo4j)

The SQLite store holds the record of each review. `graph.py` projects every finished review into Neo4j, so that
questions which need many reviews or many links at once can be asked in one query:

```
(:Consultant)-[:PREPARED]->(:Project)-[:HAS_REVIEW]->(:Review)
(:Review)-[:INCLUDES]->(:Document)
(:Review)-[:RAISED]->(:Finding)-[:FAILS]->(:Check)
(:Finding)-[:UNDER]->(:Clause)
(:Finding)-[:CITES {page, sheet, cell, row, value}]->(:Document)
(:Review)-[:PROPOSES]->(:Structure)-[:LISTED_IN {page, sheet, row, span}]->(:Document)
(:Finding)-[:CONCERNS]->(:Structure)
(:Review)-[:CROSSES]->(:Crossing)-[:SERVED_BY]->(:Structure)
```

A finding also carries the cost of an omitted structure at the DPR's own rates (`cost_low`, `cost_high`) and the
consultant's latest reply (`reply_position`, `reply_to_revision`). Importing replies updates the graph for that
submission and every later one.

A finding is one node per project, keyed by its stable observation identifier. A defect that the consultant
leaves in R2 is the same node as in R1, with two `RAISED` edges. A finding concerns a structure when it lies
within 60 m of it and cites a document that lists it (or is a ground finding).

| Question | Where |
|---|---|
| Findings carried from an earlier submission into the latest one without correction | Insights page |
| Checks that fail on most projects | Insights page |
| Checks that fail again on more than one project of the same consultant | Insights page |
| Code clauses behind most findings, and whether they are verified | Insights page |
| Consultant scorecard: findings and critical findings per submission, findings carried over, claims of compliance not borne out, and the cost of omitted structures as a share of the DPRs' own estimates | Insights page |
| Documents that hold most findings of a review | Review, **Links** tab |
| One structure: every list it is in, the crossing it serves, every finding about it | Review, **Links** tab |
| Findings, documents, checks and structures of a review as a network | Review, **Links** tab (Neo4j Visualization Library) |

The graph follows each review, decision and deletion in the background. A failure there never stops a review;
`GET /api/graph/status` reports it, and `POST /api/graph/sync` rebuilds the whole graph from the store. The graph
is off unless `NEO4J_URI`, `NEO4J_USERNAME` and `NEO4J_PASSWORD` are set. The CI runs the graph tests against a
Neo4j service.

### Asking the review graph

`ask.py` answers questions about the graph, on the review's **Ask** tab and on the Insights page (across all
projects). A question can be typed or spoken; speech is turned into English text by Sarvam `saaras:v4` in
translate mode, so an officer can ask in Hindi or another Indian language.

| Kind | How it is answered |
|---|---|
| Suggested question (nine) | A fixed Cypher query. No model. Works whenever the graph is on. Includes the omissions that would cost most and the replies of compliance not borne out. |
| Free question | The language model (`sarvam-105b`) writes one Cypher query from the graph schema. |

Safeguards for a free question:

1. The query must start with `MATCH`, `OPTIONAL MATCH`, `WITH` or `UNWIND`, must return something, and must not
   contain `CREATE`, `MERGE`, `DELETE`, `SET`, `REMOVE`, `DROP`, `LOAD`, `FOREACH`, `CALL` or an
   access-control word outside a string value. Only one statement is allowed.
2. It runs in a read-only transaction with an 8 second limit and returns at most 100 rows.
3. If Neo4j rejects it, the error goes back to the model once for a corrected query.
4. The rows are shown as returned, with the query. The answer can be read aloud (Sarvam `bulbul`). A one-paragraph answer is drafted from the rows and kept only
   if every number in it appears in the rows or the question; otherwise the answer is the row count.

### Officer agreement per check

Every decision is logged. `GET /api/feedback` counts, for each check across every project, the findings that
officers accepted, rejected and referred. Agreement is accepted divided by accepted plus rejected: the check's
precision as the officers judge it, on real submissions rather than on the synthetic benchmark. A check with
three or more decisions and agreement under one half is marked **Needs attention**, with the officers' latest
rejection remarks, so that the rule, the tolerance or the header vocabulary can be changed where it misfires.
The Insights page lists all checks; the Rule pack page shows the counts under each rule.

### The consultant's replies

The observation register has two columns for the consultant: the reply, and the position taken (Complied, Partly
complied, Not agreed, Clarified; a list in the cell). The consultant returns the register with the resubmission.
**Import replies** on the earlier review reads it back by observation identifier (`replies.py`; common wordings
such as "Partially complied" or "Noted" are understood). The reply then shows on the observation in every later
review, and the **Changes** tab of the resubmission checks each claim against what the checks found:

| Reply | Found again | Outcome |
|---|---|---|
| Complied | Yes | **Claimed complied, found again**: the claim is not borne out |
| Complied or partly complied | No | Claim borne out |
| Partly complied | Yes | Partly complied, found again |
| Not agreed or clarified | Yes | Not agreed, found again: the officer decides |
| None | Yes | No reply, found again |

Because an observation keeps its identifier from one submission to the next, this needs no matching by text.

### Tamper-evident decision log

Every officer decision is appended to the project's decision log with the SHA-256 hash of the entry before it
(`hash = SHA-256(previous hash | project, observation, decision, remark, officer, time)`). Changing, inserting or
removing an entry in the database afterwards breaks the chain from that entry on. The project page recomputes
the chain and shows whether it is intact; `GET /api/projects/{id}/decision-log/verify` does the same. The
exported observation register records the number of entries and the latest hash, so a copy sent with the letter
also fixes the end of the log: removing the last entries changes the head. Entries written before the chain
existed are kept and reported as not chained.

**Issuing the letter.** "Issue the letter" in the export menu writes the letter as sent: a number
(`DPR/<NH>/R<revision>/<serial>`), the date, the consultant as addressee, a subject, a covering paragraph and a
signature block for the Project Director, with the head of the decision log at issue printed in the footer. The
issue is entered in the same hash-chained log with the letter's number and the SHA-256 of the file, so a copy that
differs from the one sent can be shown to differ. The project page lists it as "Letter issued".

### Scanned pages (Sarvam Vision)

A page without a text layer is a scan. Without OCR the review lists it for manual reading (CP-05). With
`DHARATAL_OCR=sarvam` and `SARVAM_API_KEY`, `ocr.py` sends each such page, on its own, to Sarvam's Document AI
parse job and takes back Markdown that keeps the reading order and the tables:

- the text becomes the page's text, for parameters, counts and placeholder text;
- each Markdown table goes through the same table normaliser as a PDF table, so a scanned schedule gives records
  like a typed one and takes part in the cross-document, code and ground checks;
- a document that could not be classified from its first pages is classified again from the OCR text.

Pages read this way are listed on the coverage tab, and an observation whose evidence is on such a page says
that the value came from OCR and must be checked against the image, which the evidence viewer shows. The layer is
off by default because the page leaves the machine. Drawing volumes are not sent, and at most
`DHARATAL_OCR_MAX_PAGES` pages (25) are read per review.

### Note for approval

The observation letter goes to the consultant. The note for approval (`note.docx`, `export/note.py`) goes up the
file to the officer who decides on the DPR: the scope of the review, the observations and the reviewing officer's
decisions, the critical observations, what changed since the previous submission and whether the consultant's
replies are borne out, and a drafted recommendation. The recommendation follows a stated rule: the DPR is
returned while any critical or major observation is accepted or awaits a decision. With a second language
(`?lang=hi-IN`) each paragraph is followed by its translation, kept only where it holds every number of the
English.

### Cost of an omission

A crossing with no structure in the DPR (GT-01, GT-02) becomes a change of scope if it is found during
construction. `costing.py` prices it from the DPR's own estimate: a culvert item priced per number gives its rate;
a bridge item priced per square metre of deck gives a typical bridge of this DPR (the BOQ quantity divided by the
number of such bridges the schedules list, times the rate). A stream may need a pipe culvert or a bridge, so the
cost is a range from the cheapest to the dearest structure that would serve (stream: pipe culvert, box culvert,
minor bridge; river: minor to major bridge; railway: RUB to ROB). The observation names the BOQ item behind each
figure, and the review states the total and its share of the DPR's estimate (the sum of the BOQ item amounts).
Nothing is priced when the estimate has no item for the structure. NHAI's draft rating of DPR consultants scores the
cost of changes of scope as a share of the DPR estimate; this share is the same measure, taken before construction.

### Effect of arithmetic errors on the estimate

An amount that is not quantity × rate (AR-04) carries the difference, and a BOQ item listed twice (AR-05) carries
the repeated row's amount, both in rupees and signed (over is positive). The column's unit (lakh, crore) is applied.
The review header and the note for approval add up those that the officer has not rejected: "2 arithmetic errors
overstate the estimate by Rs 7.43 crore". Printed totals (AR-03) are left out, since a wrong total repeats the error
of its rows.

### Site verification sheet

Ground findings rest on open map data and must be verified on site. `site-visit.docx` (`export/site.py`) lists
them in order of chainage for the engineer who goes there: chainage, coordinates and a map link, the feature on the
map, the structure the DPR lists nearby, what to check, the cost if the structure is missed, and blank columns for
what was seen and the photographs. With a second language each instruction is followed by its translation, kept
only where every number is unchanged.

### Map export (KML)

The export menu writes the review as KML for Google Earth or any GIS: the submitted alignment, each observation
that stands (rejected ones are left out) in a folder per severity, and each crossing with no structure. An
observation is placed at its map evidence, or else at its chainage on the alignment. Each placemark carries the
detail, the clause relied on and the suggested action.

### Keyboard

On the observation list, `j` and `k` move to the next and previous observation, `a` accepts it and `f` refers it
(both move on), `r` opens the remark (a rejection needs one), `u` undoes the decision and `?` lists the keys. Keys do
nothing while the officer types or while a dialog or menu is open.

### Wording for the letter

When the language model is on, the officer can draft plainer wording for an observation and keep it. Kept wording is
stored per project and observation (`PUT /api/reviews/{rid}/observations/{oid}/wording`) and the letter prints it in
place of the title; an empty text goes back to the title.

### Integration with other systems

An authority's systems can follow the reviews without polling (`hooks.py`). With `DHARATAL_WEBHOOK_URL` set,
each event is POSTed as JSON:

| Event | Data |
|---|---|
| `review.completed` | project (with NH number and consultant), review, summary, coverage, links to the review and its exports |
| `review.failed` | project, review, message |
| `decision.recorded` | project, review, observation, decision, remark, officer, time, and the decision log's chain head |

With `DHARATAL_WEBHOOK_SECRET` the body is signed: `X-Dharatal-Signature: sha256=<HMAC-SHA256 of the body>`.
A delivery is retried three times with back-off, then counted as failed on the Services page; it never affects a
review. Machine clients read the API with `Authorization: Bearer <token>` for any token in `DHARATAL_API_TOKENS`
(16 characters or more), also when the workbench asks people for a password.

## 3. Performance and accuracy assessment

### Method

`dharatal synth` writes a consistent DPR package from one design: Main Report, Schedules A to D, cost estimate
with BOQ, curve report and alignment. The alignment follows the open-map centre line of NH-753B (57 km), so the
ground checks run on real geometry with real rivers and roads. The forest, sanctuary and tank polygons
are synthetic. The clean report covers the forest diversion and wildlife review, and the schedules include
a bridge across the tank. The package now includes a drawings volume: plan and profile sheets with a
structure detail line for each structure and a GAD for each bridge and underpass. A second copy gets 64 known errors and an answer key. These include the
omissions S34–S36, the land errors S37–S39, a three-day traffic count (S60), 32,000 PCU per day
without six-lane provision for new bridges (S61), a 30-year economic analysis (S62), an economic cost factor of 1.00 (S63), a GAD whose span arrangement differs from Schedule B (S64), a culvert drawn on a sheet but missing from Schedule B (S65), 6% superelevation on a flat curve (S56), 1.5 m paved shoulders (S57), a 125 mm GSB (S58) and a 35 m median opening (S59). `dharatal benchmark` reviews both and scores:

- **Detected**: an observation of the expected check exists for the seeded error.
- **Evidence located**: that observation cites the document that holds the error.
- **False alarms**: observations raised on the clean package.

### Result

| Measure | Value |
|---|---|
| Seeds | 7, 11, 23, 42 |
| Seeded errors | 256 |
| Detected | 256 (100%) |
| Evidence located | 256 |
| False alarms on the clean packages | 0 |
| Review time per package (9 files, 537–560 records, 1,954–2,095 items examined) | 0.94–1.05 s |

The full table of seeded errors and the observations they raised is in [BENCHMARK.md](BENCHMARK.md).
The engine has over 80 automated tests (units, real-document layouts, pipeline, API, wording and translation guards, graph, questions, take-off), and the workbench has an end-to-end suite.

### Calibration on the hackathon sample

The engine was then run on the sample DPR that NHAI provided for the hackathon. The sample must not be
published, so this section gives figures about the run and nothing from the documents.

| Measure | Value |
|---|---|
| Files read | 15 of 15 (PDF, XLSX, PPTX, KMZ); 14 at first calibration, before the slide reader |
| PDF pages and slides | about 650 PDF pages, of which 5 had no text layer and were listed for manual review; 39 slides |
| Worksheets | 84 |
| Tables found | about 720, of which about 220 are of a kind the checks use |
| Records extracted | about 3,800 (about 2,700 before the drawing and slide readers) |
| Checks run | 49 of the 51 available at calibration (before LA-01 to LA-04 and GT-05 to GT-07). Two code rules did not apply to this project. |
| Quantity take-off | Main carriageway: the layer quantities agree with the pavement design to the square metre. Three low-severity leads on secondary abstracts (one minor, two advisory) |
| Items examined | about 9,400 |
| Chainage labels in the alignment file that fall on the line | all, with a residual under 10 m |
| Review time on a laptop | about 100 s |

What the first run showed, and what was changed:

- **Table layouts.** Headings printed over many rows, merged cells, column-number rows and one table
  continued over several pages. The readers now share one normaliser (`ingest/grid.py`).
- **Two chainages.** Schedule A in existing chainage against Schedule B in design chainage produced false
  mismatches. The engine now carries the frame of every record and converts between the two (`frames.py`).
- **False alarms.** Every observation of the first run was read against its source page. Each kind of false
  alarm became a condition in the check, as described at the top of section 2. The number of observations
  fell by about four fifths. The benchmark stayed at full recall with no false alarm after each change.
- **Workbook formulas.** The estimate holds defects that no printed copy shows. The five workbook checks
  were added for them.
- **Large drawing volumes.** A PDF of several hundred megabytes, or one that the table reader cannot parse,
  is read as text only, and the result says so. Page images are drawn with pdfium, which opens both.
- **Drawings and the slide deck.** The first runs read the plan and profile volume, the road furniture set,
  the drawn cross-sections and the PATSC slide deck as text with no records. The text-only reader now keeps
  every word with its box, the structure boxes and GAD title blocks are read into structure records, and the
  slide deck is read with its tables. All 15 files are read; the drawn cross-sections give no records, because
  the text of a drawing comes in drawing order and is not read as prose. On the sample the reader
  found about two in three structure boxes; the rest run into map labels in the text order. A structure that
  seems absent from a drawing is therefore not reported.

Each layout met in the sample is now a test with an invented fixture (`tests/test_real_layouts.py`). No value
from the sample is in the repository.

The observations that remain were each read against the source and are the kind an officer acts on:
differences between a schedule and the estimate, counts that do not match lists, formula errors, hidden
sheets and typed amounts. Their precision has to come from officer decisions, as described below.

### The Proof page

`GET /api/proof` runs the same benchmark on the server (seeds 7, 11, 23 and 42) and lists every check the
pipeline runs with the clause it relies on (from the rule pack, or from the observations it raised) and how many
of its planted errors it found. The first call starts the run in the background and answers 202 until it is
done, in about half a minute; the result is kept on the data disk under a fingerprint of the checks, rule pack
and generator, so it is computed again only when one of them changes. On Render the run starts with the server
(`DHARATAL_PROOF_ON_START=1`). The workbench shows it on the Proof page.

### What this does and does not show

The benchmark shows that each check finds what it is designed to find and stays silent on a consistent
package. The generator and the checks were written by the same hands, so the result is an upper bound. The
calibration shows that the engine reads one real DPR end to end. One DPR is one consultant's template, and
its errors are not known in advance. Accuracy on a real DPR has to be measured this way:

1. Run the review on the DPR.
2. An officer marks each observation accepted or rejected in the workbench. The decision log records it.
3. Precision is accepted over decided. Recall needs a DPR whose errors are known from a past manual review.

The workbench already records the decisions that this measurement needs.

## 4. Limitations

| Limitation | Effect | Mitigation in place |
|---|---|---|
| Calibrated on one real DPR | Table layouts of other consultants will be missed at first | Header vocabulary and patterns are editable YAML; tables not understood are counted in the coverage statement |
| Tables of very large PDFs are not read | Values that appear only in a table of a drawing volume are not checked | The text and its place on the sheet are read, and with it the structure boxes and GAD title blocks; the document is listed with the note "tables not read"; the size limit is a setting |
| Some structure boxes on a crowded sheet are missed | A structure missing from the drawings is not reported | Drawings are a partial list: what they show is compared, what they seem to lack is not |
| Chainage conversion is interpolated | A structure can be placed up to the stated uncertainty away | Converted positions are marked inexact and matched with a wider reach |
| No OCR | Scanned pages are not read | Each unread page is listed (CP-05) for manual review |
| Drawing lines are not interpreted | Plan and profile geometry is not checked | The structure boxes and title blocks are read; the curve report and schedules carry the geometry in tabular form |
| Open map data can be out of date or incomplete | A ground observation can be a false lead, and a missing map feature gives no observation | Observations say "verify on site"; the ground layer is a file and can come from an authoritative source |
| Clause numbers partly unverified | A wrong clause number in a formal letter | Status `to_verify` is shown on the observation, in the register and in the letter |
| Linking by chainage | Two structures of one family within 60 m can be confused | Tolerances are parameters; a shift is reported as a shift |
| Single-process store | Not sized for many concurrent users | The store is behind one class; a server database replaces it |
| No authentication in the prototype | Must run on a trusted network | The API is stateless per request and ready for a gateway or single sign-on in front |

## 5. Further development

In order of value to a reviewing officer:

1. **Calibration on more real DPRs.** The hackathon sample is done. Run on past DPRs with known review
   comments, from several consultants. Extend the header vocabulary and measure precision from officer decisions.
2. **OCR and layout models** for scanned volumes and stamped drawings.
3. **Authoritative ground layers.** PM GatiShakti and BISAG-N layers, Survey of India, forest and protected-area
   boundaries, utility corridors. Further ground checks include service roads in built-up areas
   and existing right of way against Bhoomirashi land records.
4. **Rate checks.** BOQ rates against the Schedule of Rates and the MoRTH Standard Data Book.
5. **Quantity checks from geometry.** Earthwork and pavement quantities recomputed from the alignment, the
   cross-sections and the crust.
6. **Wider rule packs.** IRC:SP:73 (two-lane), IRC:SP:87 (six-lane), expressway manual, IRC:6 and IRC:112 for
   structures, road-safety audit items, circulars with effective dates.
7. **Drawing intelligence.** Structure boxes and GAD title blocks are read. Next: a layout model that keeps each
   box together when its text runs into the map labels, levels and gradients from the profile band, curve data
   from the HIP labels against the curve report, and scanned sheets.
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
| `DHARATAL_LARGE_PDF_MB` | A PDF above this size is read as text only | 60 |
| `DHARATAL_LLM_URL`, `DHARATAL_LLM_KEY`, `DHARATAL_LLM_MODEL` | Optional wording model, OpenAI-compatible | none |
| `DHARATAL_CORS` | Origins allowed to call the API | the local dev server |
