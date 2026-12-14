// Builds ../Dharatal_Proposal.docx (A4). Then render.sh converts it to PDF with LibreOffice.
// Look follows the team's earlier proposal: Calibri, black headings, plain ruled tables, hand-drawn figures.
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun,
  AlignmentType, WidthType, BorderStyle, LevelFormat, Footer, PageNumber, HeadingLevel,
  TableLayoutType, VerticalAlign, ExternalHyperlink, PageBreak,
} = require("docx");

const WORK = __dirname;
const ROOT = path.join(WORK, "..", "..");
const OUT = path.join(WORK, "..", "Dharatal_Proposal.docx");
const DIAGRAMS = path.join(WORK, "..", "diagrams");
const SHOTS = path.join(ROOT, "docs", "img");

const FONT = "Calibri";
const BODY = 21; // half-points: 10.5 pt
const SMALL = 17; // 8.5 pt in tables
const RULE_COLOUR = "1F3B57";
const GREY = "595959";
const LINK = "1F5FA8";
const CONTENT_W = 9638; // A4 width 11906 - 2 x 1134

// ---------- inline markup: **bold**, *italic*, bare https URLs become links ----------
function linked(text, opts) {
  const out = [];
  const re = /https?:\/\/[^\s]+/g;
  let last = 0, m;
  while ((m = re.exec(text)) !== null) {
    let url = m[0];
    while (/[.,;:)]$/.test(url)) url = url.slice(0, -1);
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...opts }));
    out.push(new ExternalHyperlink({ link: url, children: [new TextRun({ text: url, ...opts, color: LINK, underline: {} })] }));
    last = m.index + url.length;
    re.lastIndex = last;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...opts }));
  return out;
}
function runs(text, opts = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(...linked(text.slice(last, m.index), opts));
    const t = m[0];
    if (t.startsWith("`")) out.push(new TextRun({ text: t.slice(1, -1), ...opts, font: "Courier New", size: Math.round((opts.size || BODY) * 0.92) }));
    else if (t.startsWith("**")) out.push(...linked(t.slice(2, -2), { ...opts, bold: true }));
    else out.push(...linked(t.slice(1, -1), { ...opts, italics: true }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(...linked(text.slice(last), opts));
  return out;
}

const P = (text, o = {}) => new Paragraph({
  children: runs(text, o.run || {}),
  spacing: { after: o.after ?? 100, before: o.before ?? 0, line: 259 },
  alignment: o.align, keepNext: o.keepNext, keepLines: o.keepLines,
});
const H1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(text)] });
const H2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(text)] });
const B = (text) => new Paragraph({ numbering: { reference: "bullets", level: 0 }, children: runs(text), spacing: { after: 50, line: 259 } });
const N = (text, ref = "steps") => new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(text), spacing: { after: 50, line: 259 } });
const caption = (text) => new Paragraph({
  children: runs(text, { size: 17, color: GREY }), alignment: AlignmentType.CENTER, spacing: { before: 50, after: 160, line: 240 },
});
const tableCaption = (text) => new Paragraph({
  children: runs(text, { size: 17, color: GREY }), keepNext: true, spacing: { before: 80, after: 50, line: 240 },
});
const spacer = (after = 120) => new Paragraph({ children: [new TextRun({ text: "", size: 4 })], spacing: { after, line: 80, lineRule: "exact" } });

// ---------- tables: plain black rules, bold header and first column, no fills ----------
const border = { style: BorderStyle.SINGLE, size: 4, color: "000000" };
const borders = { top: border, bottom: border, left: border, right: border };
function cellParas(content, o) {
  const items = Array.isArray(content) ? content : [content];
  return items.map((t) => new Paragraph({
    children: runs(String(t), { size: o.size || SMALL, bold: o.bold }),
    spacing: { after: 10, line: 240 }, keepNext: o.keepNext,
  }));
}
function table(widths, header, rows, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const scale = CONTENT_W / total;
  const w = widths.map((x) => Math.round(x * scale));
  const mk = (cells, isHeader, rowIdx) => new TableRow({
    tableHeader: isHeader, cantSplit: true,
    children: cells.map((c, i) => new TableCell({
      width: { size: w[i], type: WidthType.DXA }, borders, verticalAlign: VerticalAlign.TOP,
      margins: { top: 30, bottom: 30, left: 90, right: 90 },
      children: cellParas(c, {
        size: o.size, bold: isHeader || (o.boldFirstCol !== false && i === 0),
        keepNext: o.keepTogether && rowIdx < rows.length - 1,
      }),
    })),
  });
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w, layout: TableLayoutType.FIXED,
    rows: [...(header ? [mk(header, true, -1)] : []), ...rows.map((r, idx) => mk(r, false, idx))],
  });
}

function image(full, widthCm, alt) {
  const data = fs.readFileSync(full);
  const ratio = data.readUInt32BE(20) / data.readUInt32BE(16); // PNG IHDR height / width
  const wPx = Math.round(widthCm / 2.54 * 96);
  return new Paragraph({
    alignment: AlignmentType.CENTER, keepNext: true, keepLines: true, spacing: { before: 100, after: 0 },
    children: [new ImageRun({ type: "png", data, transformation: { width: wPx, height: Math.round(wPx * ratio) },
      altText: { title: alt, description: alt, name: path.basename(full) } })],
  });
}
const diagram = (name, widthCm, alt) => image(path.join(DIAGRAMS, `${name}.png`), widthCm, alt);
const shot = (name, widthCm, alt) => image(path.join(SHOTS, `${name}.png`), widthCm, alt);

// ---------- title block ----------
const infoRow = (label, text) => new TableRow({
  cantSplit: true,
  children: [
    new TableCell({ width: { size: 2600, type: WidthType.DXA }, borders, margins: { top: 20, bottom: 20, left: 90, right: 90 },
      children: [new Paragraph({ children: [new TextRun({ text: label, bold: true, size: 19 })] })] }),
    new TableCell({ width: { size: CONTENT_W - 2600, type: WidthType.DXA }, borders, margins: { top: 20, bottom: 20, left: 90, right: 90 },
      children: [new Paragraph({ children: runs(text, { size: 19 }) })] }),
  ],
});
const titleBlock = [
  new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "NHAI Innovation Hackathon 8.0  |  Proposal and Concept Note", size: 24 })], spacing: { after: 40 } }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Dharatal", size: 40, bold: true })], spacing: { after: 20 } }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Every claim in a highway DPR, checked three ways", size: 30 })], spacing: { after: 160 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: RULE_COLOUR, space: 6 } } }),
  new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: [2600, CONTENT_W - 2600], layout: TableLayoutType.FIXED,
    rows: [
      infoRow("Programme", "To identify innovative, AI-enabled solutions for automating checks involved in the review and validation of Detailed Project Reports (DPRs) for National Highway projects"),
      infoRow("Solution", "**Dharatal** (धरातल, \"ground level\"): a DPR review engine and officer workbench"),
      infoRow("Team member 1", "Pallab Das, 3rd Year, Software and Systems Engineering"),
      infoRow("Team member 2", "Aditya Arnav, 4th Year, Computer Science and Engineering"),
      infoRow("Team member 3", "Sriram, 3rd Year, Software and Systems Engineering"),
      infoRow("Institution", "Vellore Institute of Technology"),
      infoRow("Team size", "3"),
      infoRow("Live prototype", "https://dharatal.pallabdas.me"),
      infoRow("Source code", "https://github.com/PDGamerSG/dharatal"),
      infoRow("Data used", "Synthetic DPR packages for every public figure; the NHAI sample DPR was used locally for calibration only and is not reproduced here"),
    ],
  }),
  spacer(80),
];

// ---------- content ----------
const C = [];
const add = (...xs) => C.push(...xs);

add(H1("1. Summary"));
add(P("A Detailed Project Report (DPR) for a National Highway makes thousands of small claims: a bridge at this chainage with this span, a curve of this radius, a quantity at this rate. Today an officer checks a sample of them by hand. **Dharatal** reads every volume of a submission and tests every claim it can read three ways: **against the DPR itself** (do the schedules, the report, the drawings and the estimate agree, and is the arithmetic right), **against the codes** (IRC and MoRTH limits in an editable rule pack), and **against the ground** (does the road have a structure wherever its alignment crosses a stream, a railway or a classified road). Each finding is an observation with its evidence (document, page, table, row, value), the requirement relied upon, a severity and a suggested compliance action, and it waits for the officer's decision."));
add(P("The prototype is live and open source. It runs 83 deterministic checks. On four synthetic DPR packages with 64 planted errors each, it finds all 256, cites the right document for each, and raises nothing on the clean packages, in about one second per package. It also reads the sample DPR that NHAI provided end to end: all 15 files, about 650 PDF pages, 39 slides and 84 worksheets, in under two minutes on a laptop. It needs no GPU, no licence fee and no internet connection for the checks."));

add(H1("2. Background and problem"));
add(P("**DPR review is manual and sample-based, so errors reach construction, where they cost the most.**"));
add(P("The notice describes the situation plainly. A DPR runs to several thousand pages of reports, drawings, technical schedules, BOQs, estimates and surveys. Review is largely manual, so the volume cannot always be examined in full. The quality of observations depends on the officer's experience and workload. Compliance with IRC codes, MoRTH specifications and circulars is checked by hand against references that keep changing. Quantities and costs are checked on a sample basis, so errors and duplicated items often surface only at execution [1]."));
add(P("**Why it matters to the Authority.** NHAI rates DPR consultants on a 100-point scale [2], and its 2025 policy allows fines up to Rs 40 lakh and debarment up to two years for consultant lapses [3]. The DPR terms of reference tie payment to an eight-stage checklist, with the technical schedules as stage 5 [4]. A CAG audit of rural roads found roads built without the cross-drainage structures they needed [5]; that audit is not about National Highways, and it is cited only to show that a missing structure is a known kind of failure."));
add(P("**A gap no document comparison can close.** We read eight public repositories built for this problem statement on 9 December 2026 [6]. All check the DPR against itself and against the codes. None checks it against the ground. A DPR can agree with itself in every volume and still be wrong: if the survey missed a stream, the schedule, the drawings and the estimate are all wrong together."));

add(diagram("three-tests", 15.5, "The three tests: against itself, against the codes, against the ground"));
add(caption("**Figure 1.** The three tests. The third catches errors that every volume repeats. Examples are from the synthetic demo package."));

add(H1("3. Proposed solution"));
add(P("**Dharatal reads every row of every table, checks it, and hands the officer a ranked register in which every finding opens the page it came from.**"));
add(tableCaption("**Table 1.** What the officer gets"));
add(table([2400, 7238], ["Output", "What it holds"], [
  ["Observation register", "Severity (Critical, Major, Minor, Advisory), evidence (document, page, table, row, cell, value), requirement (code and clause, or the rule of consistency), suggested compliance action. Excel and Word."],
  ["Page opened at the row", "The workbench shows the cited PDF page with the row outlined, one click from each finding."],
  ["Coverage statement", "What was read, how many items each check examined, which checks did not apply, and which pages could not be read. A check that examined nothing is never reported as passed."],
  ["Corridor view", "A strip plan and a map with crossings, proposed structures and observations on one chainage axis."],
  ["Resubmission review", "Observations sorted into resolved, still open and new. Officer decisions carry over; the consultant's replies are read back and every \"complied\" that the checks still find is listed."],
  ["Drafts for issue", "A numbered letter to the consultant, a note for approval, and a site verification sheet for ground findings. Rejected observations are left out."],
  ["Weight of an error", "A crossing with no structure is priced at the DPR's own BOQ rates; each arithmetic error says by how many rupees it moves the estimate."],
  ["Tamper-evident log", "Every officer decision is hash-chained; an issued letter's SHA-256 is entered in the same chain."],
  ["Indian languages", "Each finding in Hindi or nine other Indian languages, read aloud, with dictated remarks. A translation is kept only if every number is unchanged."],
], { keepTogether: true }));
add(spacer(60));
add(P("Every finding is marked as machine-generated and waits for the officer. The tool assists the reviewer, as the notice asks; it does not approve or reject a DPR."));

add(H2("3.1 Process flow"));
add(N("**Read.** PDFs with their text layer (words, tables, the box of each row, the caption above each table); workbooks cell by cell, with formulas and formula errors; slide decks with their tables; drawing volumes as words with their place on the sheet; the alignment from KML or KMZ."));
add(N("**Classify** each file (Main Report, Schedules A to D, estimate, curve report, drawings) from its name and text."));
add(N("**Extract.** Table headings map to roles (chainage, span, radius, quantity, rate, amount) through an editable vocabulary. Every value keeps its source: file, page, table, row, cell."));
add(N("**Align chainage.** Existing and design chainage are told apart and converted, so a structure in Schedule A and Schedule B is compared at the same place."));
add(N("**Check** with 83 deterministic checks (Table 3). Code limits live in a YAML rule pack; each rule cites its clause and says whether the clause was cross-checked."));
add(N("**Locate on the ground.** The alignment is projected to metres; every watercourse, railway and road it crosses gets a chainage and is matched to the structures in the DPR."));
add(N("**Report** observations with stable identifiers, so a later submission is compared with this one."));
add(N("**Decide and issue.** The officer accepts, rejects with a remark, or refers each finding; the letter is issued from the accepted ones."));
add(diagram("process-flow", 17.0, "Process flow from reading the files to issuing the letter"));
add(caption("**Figure 2.** Process flow. Today: runs on the live prototype. A rejected finding is recorded and measures each check's precision."));

add(H2("3.2 Where AI is used, and where it is not"));
add(P("A wrong observation costs the officer time and costs the tool its credibility, so findings are computed, not generated. Every number in an observation is read from the document or recomputed from it. Document intelligence does the reading: layout analysis, table structure, header understanding and document classification. A language model is optional and limited to language, and each output is guarded."));
add(tableCaption("**Table 2.** Optional language features and their guards (Sarvam AI; off by default)"));
add(table([2600, 3500, 3538], ["Feature", "What it does", "Guard"], [
  ["Wording for the letter", "Rewrites one finding as letter prose", "Discarded if it contains any number that is not in the finding"],
  ["Translation and read-out", "Hindi and nine other Indian languages; speech", "Kept only if every number is unchanged"],
  ["Dictation", "Officer's remark by voice", "Officer sees and edits the text before saving"],
  ["Scanned pages (OCR)", "Reads pages with no text layer", "Off unless turned on; otherwise the pages are listed for manual review"],
  ["Questions to the review graph", "Plain question to a read-only graph query", "Write queries refused; runs in a read-only transaction; answer keeps only numbers from the rows"],
], { keepTogether: true }));
add(spacer(60));
add(P("Without any of these the system still runs fully, on an air-gapped machine."));

add(H1("4. Coverage of the problem statement"));
add(tableCaption("**Table 3.** Areas of the notice, and the checks that answer each"));
add(table([2500, 4300, 2838], ["Area in the notice", "What Dharatal does", "Checks and code"], [
  ["i. Information extraction", "Reads reports, schedules, tables, workbooks, slide decks, drawings (structure boxes of plan and profile sheets, GAD title blocks), BOQs and estimates into typed records with provenance", "ingest/, extract/ (incl. drawings.py)"],
  ["ii. Technical validation", "Geometry, structures, pavement, traffic, junctions, median openings, hydrology and economics against IRC and MoRTH limits in a dated YAML rule pack", "GEO (13), STR (8), PAR (4), PV (2), TR (7), MO (2), JN (1), HY (1), EC (3), EN (1)"],
  ["iii. Technical schedule validation", "Schedules against the report, drawings, estimate and slide deck: structures by chainage and type, spans, counts against lists, one value per key parameter", "XD (6), QT (4), LA (4)"],
  ["iv. Completeness and consistency", "Required volumes and chapters, blank or undecided cells, placeholder text, unread pages; stretch arithmetic, totals, quantity x rate, duplicates, workbook formulas", "CP (5), AR (8), WB (5)"],
  ["v. Review observations", "Each observation with evidence, requirement, severity, action, confidence and the note \"Machine-generated finding. For review by the officer.\"", "models.py, export/"],
  ["Beyond the notice: the ground", "Crossings with no structure, forest land and protected areas the DPR does not address, alignment length against stated length", "GT (9)"],
], { keepTogether: true }));
add(spacer(60));
add(P("The counts in brackets add up to 83 checks. Each check registers how many items it examined and how many it flagged."));

add(H2("4.1 Expected characteristics"));
add(B("**Evidence on every observation:** document, chapter, page, table or drawing reference, the extracted value, the clause relied upon, and a suggested compliance action."));
add(B("**Severity:** Critical (affecting approval), Major, Minor and Advisory, as the notice suggests."));
add(B("**Confined to the sources:** no generated number reaches an observation; optional wording is rejected if its numbers differ from the facts."));
add(B("**Assists, does not replace:** every finding is marked for the officer, and nothing leaves the tool until the officer accepts it."));

add(H1("5. Architecture and implementation"));
add(P("**One Python service and one web application, in one Docker image. The checks need no other service.**"));
add(diagram("architecture", 17.0, "Architecture: officer, workbench, API, readers, records, checks, observations, store, exports, optional services"));
add(caption("**Figure 3.** Architecture, following one review. Today: one Render service. Dashed: optional services; the checks run without them."));
add(tableCaption("**Table 4.** Components"));
add(table([2300, 4900, 2438], ["Component", "What it does", "Where it lives"], [
  ["Readers", "PDF words, tables, row boxes and captions; workbook values and formulas; slide decks; KML and KMZ. Very large PDFs are read as text with the box of each word.", "engine/dharatal/ingest/"],
  ["Extraction", "Table headings to roles through an editable vocabulary; rows to records that keep their source; parameters from prose; structures from drawings.", "engine/dharatal/extract/"],
  ["Chainage frames", "Conversion between existing and design chainage from every row that prints both.", "engine/dharatal/frames.py"],
  ["Ground", "Projects the alignment; finds crossings and how long it runs inside forest and protected areas.", "engine/dharatal/geo/"],
  ["Checks and rule packs", "The 83 checks; code limits, vocabulary and completeness lists as YAML.", "engine/dharatal/checks/, packs/"],
  ["API and store", "FastAPI; projects, reviews, decisions and the hash-chained log in SQLite.", "engine/dharatal/api/, store.py"],
  ["Exports", "Register (XLSX); letter, note for approval and site sheet (DOCX); KML.", "engine/dharatal/export/"],
  ["Workbench", "React, TypeScript, Tailwind, shadcn/ui, MapLibre; Playwright end-to-end tests.", "web/"],
  ["Review graph", "Optional Neo4j projection: findings carried over, checks failing across projects, questions in plain words.", "engine/dharatal/graph.py, ask.py"],
], { keepTogether: true }));
add(spacer(60));
add(P("**Technology stack.** Python 3.11, FastAPI, pdfplumber, pypdfium2, openpyxl, Shapely, python-docx and SQLite for the engine; React, Vite, TypeScript, Tailwind CSS and MapLibre GL JS for the workbench; Neo4j for the optional review graph; Sarvam AI for the optional language features; Docker and a Render Blueprint for hosting. All open-source components are under permissive licences, apart from the Neo4j Community server (GPL-3.0), which runs as a separate optional service."));

add(H2("5.1 How the officer and the consultant use it"));
add(diagram("user-interaction", 17.0, "User interaction: officer, consultant, approving officer and site engineer"));
add(caption("**Figure 4.** User interaction. Today: every step runs in the workbench. The consultant's self-check is optional."));
add(P("The consultant can run the same checks before submitting, so errors are corrected before the Authority sees them. The Authority could ask for the self-check report with each submission."));
add(shot("workbench", 12.5, "Review workbench: corridor strip, observation list, cited page with the row outlined"));
add(caption("**Figure 5.** The review workbench on the synthetic demo package: corridor strip, observation list and the cited page with the row outlined."));

add(H1("6. Sample output"));
add(P("Two observations from the synthetic demo package, as the register prints them. The full register, letter and result are in the submission folder (samples/)."));
add(tableCaption("**Table 5.** A cross-document observation and a ground observation"));
add(table([2000, 3819, 3819], ["Field", "XD-02, Critical", "GT-01, Critical"], [
  ["Finding", "Light vehicular underpass at 17+512 is in Schedule B but not in the Main Report", "No cross-drainage structure within 150 m of the river crossing at 51+308"],
  ["Evidence", "Schedule B, page 3, table 5, row 4: \"17+512, LVUP, 1 x 12.0\". Main Report, page 3, Table 6.4: 7 underpass rows, none within 300 m", "Open map data: river crosses the alignment at 51+308. Nearest bridge or culvert in the structure lists: 51+800, 492 m away"],
  ["Requirement", "Internal consistency: every structure in the schedules must be in the report, drawings and estimate", "Agreement with site conditions: a cross-drainage structure wherever the highway crosses a watercourse"],
  ["Weight", "Not priced: the structure is in the schedule; only the listing in the report is missing", "At the DPR's own rates: about Rs 6.46 crore (minor bridge) to Rs 20.55 crore (major bridge)"],
  ["Action", "Add the structure to the report or remove it from the schedule, and align the drawings and estimate", "Verify on site and on the survey; if the watercourse exists, add a structure to Schedule B, drawings and estimate"],
  ["Status", "Machine-generated finding. For review by the officer.", "Machine-generated finding. For review by the officer."],
], { keepTogether: true }));
add(spacer(60));
add(P("On this package the review raised 78 observations (5 Critical, 58 Major, 11 Minor, 4 Advisory) from 9 files, 56 PDF pages and 560 records, examining 2,095 items in 0.97 s."));

add(H1("7. Performance and accuracy"));
add(P("**Method.** `dharatal synth` writes a consistent DPR package from one design: Main Report, Schedules A to D, estimate with BOQ, curve report, drawings and an alignment that follows the open-map centre line of NH-753B (57 km), so the ground checks run on real rivers and roads. A second copy gets 64 known errors and an answer key. `dharatal benchmark` reviews both. An error counts as detected when an observation of the expected check exists, and as located when that observation cites the document that holds the error."));
add(tableCaption("**Table 6.** Seeded-error benchmark (seeds 7, 11, 23, 42)"));
add(table([5000, 4638], ["Measure", "Result"], [
  ["Seeded errors", "256 (64 per package)"],
  ["Detected", "256 (100%)"],
  ["Detected with evidence in the document that holds the error", "256"],
  ["Observations raised on the four clean packages (false alarms)", "0"],
  ["Review time per package (9 files, 537 to 560 records)", "0.94 to 1.05 s"],
  ["Engine tests", "214 passed, 2 skipped (graph tests without Neo4j), 14 December 2026"],
], { keepTogether: true }));
add(spacer(60));
add(P("**Calibration on the NHAI sample.** The sample may not be shared, so only figures about the run are given here, and no finding from it. The engine read all 15 files (PDF, XLSX, PPTX, KMZ): about 650 PDF pages (5 without a text layer, listed for manual review), 39 slides and 84 worksheets; about 720 tables; about 3,800 records; about 9,400 items examined; about 100 s on a laptop. Every chainage label in the alignment file fell on the line within 10 m."));
add(P("The first run exposed what synthetic documents hide: headings printed over many rows, two chainage systems in one DPR, estimate formulas that no printed copy shows, and drawing volumes of several hundred megabytes. The readers and checks were changed for each, every observation of the first run was read against its source page, and each kind of false alarm became a condition in its check. The number of observations fell by about four fifths while the benchmark stayed at full recall with no false alarm."));
add(P("**What this shows, and what it does not.** The benchmark shows that each check finds what it is designed to find and stays silent on a consistent package. The generator and the checks were written by the same team, so it is an upper bound. Accuracy on real DPRs has to come from officer decisions: precision is accepted over decided, which the workbench already records per check."));

add(H1("8. Deployment, scaling and monitoring"));
add(diagram("deployment", 13.5, "Deployment workflow from a pushed branch to the live site"));
add(caption("**Figure 6.** Deployment. Today: every pull request runs four CI jobs (engine tests with the benchmark gate, web, Docker image, end-to-end); a merge to main deploys to Render."));
add(diagram("scaling", 16.0, "Scaling plan: gateway, load balancer, stateless API, queue, workers, storage"));
add(caption("**Figure 7.** Scaling. Today: one service and SQLite. Dashed: the plan for many users. A review is independent of every other review, so reviews run in parallel."));
add(diagram("monitoring", 14.5, "Monitoring: signals measured today and planned alerts"));
add(caption("**Figure 8.** Monitoring. Solid: runs today. Dashed: planned alerting on the same signals."));
add(P("**Sustainability.** Code limits, required volumes, header vocabulary and parameter patterns are YAML files that an engineer can read and edit, so a new circular is a data change, not a code change. Each rule carries the date it came into force and its verification status. The ground layer is a plain file per project, so open map data can be replaced by PM GatiShakti, Survey of India or Parivesh layers without changing the checks."));

add(H1("9. Fit with NHAI systems"));
add(tableCaption("**Table 7.** Integration points (designed, not yet connected)"));
add(table([2400, 7238], ["System", "Integration"], [
  ["Data Lake 3.0", "A DPR submission triggers a review; observations return as a structured register; consultant replies and officer decisions stay against the same observation ids [7]"],
  ["PM GatiShakti (BISAG-N)", "Authoritative ground layers (drainage, railways, forest and protected-area boundaries, utilities) in place of open map data [8]"],
  ["Parivesh", "Forest and wildlife boundaries, to check that the DPR lists every clearance the alignment needs"],
  ["Bhoomirashi", "Land acquisition extents against the right of way in the schedules"],
  ["Infracon", "Consultant identity, for consultant-wise error statistics that support the existing consultant rating [9]"],
], { keepTogether: true }));
add(spacer(60));

add(H1("10. Against the evaluation criteria"));
add(table([2400, 7238], ["Criterion (marks)", "Evidence"], [
  ["Innovation (30)", "The DPR is checked against the ground, which document comparison cannot do. A coverage statement makes the limits of the automated review visible. Stable observation ids turn resubmission review into a comparison. Drawings and the PATSC slide deck join the schedule checks."],
  ["Feasibility (30)", "Working prototype, live and open source; 256 of 256 planted errors found with no false alarm; the NHAI sample read end to end; no GPU, licence fee or internet needed for the checks."],
  ["Scalability and sustainability (20)", "Stateless review per submission; one Docker image; Render Blueprint and Docker Compose; rules and vocabulary as dated YAML; a rule pack per authority (state PWDs, NHIDCL, BRO use the same IRC family)."],
  ["Presentation and documentation (20)", "This proposal, a pitch deck, technical documentation, architecture notes, benchmark, sample outputs, user guide and a judge guide that maps each deliverable to a command."],
], { keepTogether: true }));
add(spacer(60));

add(H1("11. Limitations and further development"));
add(tableCaption("**Table 8.** Limitations, stated plainly"));
add(table([3000, 6638], ["Limitation", "Effect and mitigation"], [
  ["Calibrated on one real DPR", "Other consultants' layouts will be missed at first. Vocabulary is editable YAML, and tables not understood are counted in the coverage statement."],
  ["Drawings read for their text", "Structure boxes and GAD title blocks are read; drawing lines are not. About one box in three on a crowded sheet is missed, so a structure that seems absent from the drawings is not reported."],
  ["Scanned pages", "Read only with Sarvam Vision turned on; otherwise listed for manual review."],
  ["Clause numbers", "Some rules are marked \"to verify\" and must be confirmed against licensed copies of the codes before a formal letter."],
  ["Open map data", "Can be out of date or incomplete. A ground observation is a lead to verify on site, not a fact."],
  ["Prototype hosting", "Single process with SQLite; production needs single sign-on and a server database (Figure 7)."],
], { keepTogether: true }));
add(spacer(60));
add(P("**Next, in order of value to a reviewing officer:**"));
add(N("Calibrate on past DPRs with known review comments, from several consultants, and measure precision from officer decisions.", "next"));
add(N("OCR and layout models for scanned volumes and stamped drawings; levels and gradients from the profile band.", "next"));
add(N("Authoritative ground layers (PM GatiShakti, Survey of India, Parivesh) and a digital elevation model.", "next"));
add(N("BOQ rates against the Schedule of Rates; earthwork recomputed from cross-sections.", "next"));
add(N("Wider rule packs (six-lane and expressway manuals, IRC:6 and IRC:112, circulars with effective dates).", "next"));
add(N("Integration with Data Lake, single sign-on and role-based access; a pilot in one Regional Office.", "next"));

add(H1("12. Submission contents and how to verify"));
add(table([3300, 6338], ["Item (notice deliverable)", "Where"], [
  ["1. Concept note", "This document (Dharatal_Proposal.pdf); also docs/CONCEPT_NOTE.md"],
  ["2. Working prototype", "https://dharatal.pallabdas.me (choose \"Open the live dashboard\"); or run `dharatal review <folder>` from the source"],
  ["3. Sample outputs", "samples/: observation register (XLSX), letter (DOCX), full result (JSON)"],
  ["4. Technical documentation", "Dharatal_Technical_Documentation.pdf; docs/TECHNICAL.md and docs/ARCHITECTURE.md"],
  ["5. Source code", "Dharatal_Source.zip and https://github.com/PDGamerSG/dharatal"],
  ["Presentation", "Dharatal_Pitch.pptx and Dharatal_Pitch.pdf"],
  ["Judge guide", "JUDGING.md: each deliverable and criterion mapped to a command and the expected result"],
], { keepTogether: true }));
add(spacer(60));
add(P("**Fastest check.** Open the live site and the Proof page (one minute each). On a clean checkout, `scripts/verify.sh` runs every CI check and ends with \"All checks passed.\" No API key is needed."));
add(P("**Data policy.** The sample DPR that NHAI provided is not in the repository, the zip or this document. Everything shown uses synthetic documents written by `dharatal synth`; the demo corridor uses open map data (© OpenStreetMap contributors, ODbL) for the centre line, with synthetic forest, sanctuary and tank polygons."));

// ---------- References ----------
add(H1("References"));
const refs = [
  "NHAI, Public Notice (Hackathon 8.0), problem statement and deliverables, 2026 (supplied to participants).",
  "Devdiscourse, NHAI ratings of DPR consultants. https://www.devdiscourse.com/article/science-environment/3775304-nhai-names-chaitanya-pentacle-lt-as-top-highway-dpr-consultants",
  "India Infra Hub, new NHAI policy on penalties and debarment. https://indiainfrahub.com/featured/new-nhai-policy-zero-tolerance-towards-faulty-contractors-penalty-up-to-rs-10-crore-and-debarment-from-nhai-projects/",
  "Infracon, example DPR consultancy contract with the eight-stage checklist. https://infracon.nic.in/WriteReadData/consultantprojectsDPR/179_File6337423523.pdf",
  "Comptroller and Auditor General of India, performance audit of rural roads, 2022. https://cag.gov.in/webroot/uploads/download_audit_report/2022/PERFOR~1-0639c1c254c0c28.63790710.pdf",
  "Dharatal team, research notes, section 3 (eight public repositories read on 9 December 2026). https://github.com/PDGamerSG/dharatal/blob/main/docs/RESEARCH.md",
  "Digital India Corporation, Data Lake 3.0. https://dic.gov.in/datalake-3-0/",
  "The Hawk, PM GatiShakti integrates over 1,800 data layers. https://www.thehawk.in/news/economy-and-business/pm-gatishakti-integrates-over-1800-data-layers-in-five-years",
  "Infracon, register of consultants. https://infracon.nic.in",
  "Dharatal team, seeded-error benchmark. https://github.com/PDGamerSG/dharatal/blob/main/docs/BENCHMARK.md",
];
refs.forEach((t) => add(new Paragraph({
  numbering: { reference: "refs", level: 0 }, children: linked(t, { size: 16 }), spacing: { after: 10, line: 215 },
})));

// ---------- document ----------
const doc = new Document({
  creator: "Team Dharatal",
  lastModifiedBy: "Team Dharatal",
  title: "Dharatal: Proposal and Concept Note, NHAI Innovation Hackathon 8.0",
  subject: "Automated review and validation of DPRs for National Highway projects",
  styles: {
    default: { document: { run: { font: FONT, size: BODY } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "000000" },
        paragraph: { spacing: { before: 220, after: 100 }, keepNext: true, keepLines: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 22, bold: true, color: "000000" },
        paragraph: { spacing: { before: 140, after: 70 }, keepNext: true, keepLines: true, outlineLevel: 1 } },
    ],
  },
  numbering: {
    config: [
      { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] },
      { reference: "steps", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360, hanging: 300 } } } }] },
      { reference: "next", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360, hanging: 300 } } } }] },
      { reference: "refs", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "[%1]", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 480, hanging: 480 } }, run: { size: 16 } } }] },
    ],
  },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    footers: {
      default: new Footer({ children: [new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [
          new TextRun({ text: "Page ", size: 16, color: GREY }),
          new TextRun({ children: [PageNumber.CURRENT], size: 16, color: GREY }),
          new TextRun({ text: " of ", size: 16, color: GREY }),
          new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 16, color: GREY }),
        ],
      })] }),
    },
    children: [...titleBlock, ...C],
  }],
});

Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log("wrote", OUT); });
