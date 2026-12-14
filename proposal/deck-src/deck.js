// Hackathon pitch deck template (pptxgenjs 3.12). node deck.js <out.pptx>
// Distilled from the ReleaseGate, RelayProof, ThokDesk and Kavach decks: one theme, named layouts,
// PowerPoint sections, a kicker label above each claim headline, ruled lists instead of bullets,
// big numbers with sources, Excalidraw diagrams tinted to the slide paper, speaker notes on every slide,
// and two embedded fonts (Epilogue for titles and big numbers, Golos Text for everything else).
//
// To make a real deck: fill CFG and THEME (THEME colours come from the product's own CSS tokens),
// replace every <angle-bracket> placeholder, put screenshots in img/ and diagrams in img/diagrams/,
// delete slides the brief does not need, and keep speaker notes on every slide.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require("./apply_theme.js");

const OUT = process.argv[2] || "Pitch.pptx";
const IMG = (f) => path.join(__dirname, "img", f);

// ---------- 1. Fill these ----------
const CFG = {
  product: "Dharatal",
  tagline: "Every claim, checked three ways.",
  pitch: "Dharatal reads every volume of a National Highway DPR and tests each claim against the DPR itself, the IRC and MoRTH codes, and the ground. Every finding carries its page, value and clause, and waits for the officer.",
  creed: "Code finds. Evidence shows. The officer decides.",
  event: "NHAI INNOVATION HACKATHON 8.0   ·   AUTOMATED DPR REVIEW",
  team: "Pallab Das  ·  Aditya Arnav  ·  Srirram",
  live: "dharatal.pallabdas.me",
  repo: "github.com/PDGamerSG/dharatal",
  synthetic: "All project data shown is synthetic.",
};
// Theme colours from the workbench CSS tokens (web/src/index.css): green primary, near-white paper, slate ink.
const THEME = {
  name: "Dharatal",
  headFontFace: "Epilogue",
  bodyFontFace: "Golos Text",
  colors: {
    dk1: "1B2229", // ink
    lt1: "F5F7F4", // paper
    dk2: "5E6670", // muted text
    lt2: "E6ECE8", // panel fill
    accent1: "0F6B4C", // brand green
    accent2: "067647", // status good
    accent3: "B42318", // status bad
    accent4: "D3D9D4", // hairline rules
    accent5: "F2A93B", // saffron, on dark slides
    accent6: "B54708", // status warning
    hlink: "0F6B4C",
    folHlink: "5E6670",
  },
};
const SECTION = {
  open: CFG.product,
  p1: "01   The problem",
  p2: "02   Why it matters",
  p3: "03   How it works",
  p4: "04   Does it work",
  p5: "05   Adoption and next steps",
};

// ---------- 2. Setup ----------
const HEX = THEME.colors;
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = `${CFG.product}: pitch`;
pres.author = `Team ${CFG.product}`;
const C = pres.SchemeColor;
const INK = C.text1, MUTED = C.text2, PAPER = C.background1, PANEL = C.background2;
const ACCENT = C.accent1, GOOD = C.accent2, BAD = C.accent3, RULE = C.accent4, ACCENT2 = C.accent5, WARN = C.accent6;
// Dark slides cannot use scheme colours for status, so they get their own light tints.
const DARK = { good: "3FCF8E", info: "6CB8F5", bad: "FF6D69", warn: "F2A93B", soft: "B9C0C6", line: "3A4147" };
const HEAD = "+mj-lt";
const L = 0.7, W = 11.93, R = L + W; // the grid: 0.7 in margins

const footer = { text: { text: CFG.product, options: { x: L, y: 6.98, w: 3, h: 0.3, fontSize: 9, color: MUTED, margin: 0 } } };
const slideNumber = { x: R - 0.6, y: 6.98, w: 0.6, h: 0.3, fontSize: 9, color: MUTED, align: "right", margin: 0 };
pres.defineSlideMaster({ title: "Dark", background: { color: INK }, objects: [] });
pres.defineSlideMaster({
  title: "Content",
  background: { color: PAPER },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: L, y: 0.72, w: W, h: 0.62, fontSize: 28, bold: true, color: INK, align: "left", valign: "top", margin: 0 }, text: "" } },
    footer,
  ],
  slideNumber,
});

// ---------- 3. Helpers ----------
let n = 0;
const name = (s) => `${s} ${++n}`;
const sections = new Set();
function newSlide(master, section) {
  if (!sections.has(section)) { pres.addSection({ title: section }); sections.add(section); }
  return pres.addSlide({ masterName: master, sectionTitle: section });
}
function txt(s, text, o) {
  const bold = o.fontFace === HEAD && o.bold === undefined ? { bold: true } : {};
  s.addText(text, { isTextBox: true, margin: 0, color: INK, fontSize: 14, valign: "top", objectName: name("Text"), ...bold, ...o });
}
function kicker(s, label, color = ACCENT) {
  txt(s, label.toUpperCase(), { x: L, y: 0.42, w: 9, h: 0.24, fontSize: 10.5, bold: true, color, charSpacing: 2 });
}
/** A content slide: kicker, claim headline, speaker notes. */
function content(sectionKey, title, notes) {
  const s = newSlide("Content", SECTION[sectionKey]);
  kicker(s, SECTION[sectionKey]);
  s.addText(title, { placeholder: "title" });
  s.addNotes(notes);
  return s;
}
function rule(s, x, y, w, color = RULE, width = 0.75) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color, width }, objectName: name("Rule") });
}
function vrule(s, x, y, h, color = RULE) {
  s.addShape(pres.shapes.LINE, { x, y, w: 0, h, line: { color, width: 0.75 }, objectName: name("Rule") });
}
function panel(s, x, y, w, h, fill = PANEL) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { type: "none" }, objectName: name("Panel") });
}
/** Screenshot with a hairline frame. A missing file draws a labelled placeholder so the deck still builds. */
function picture(s, file, x, y, w, h, alt, frame = RULE) {
  if (!fs.existsSync(IMG(file))) {
    panel(s, x, y, w, h);
    txt(s, `[ ${file} ]\n${alt}`, { x: x + 0.2, y: y + h / 2 - 0.4, w: w - 0.4, h: 0.8, fontSize: 12, color: MUTED, align: "center", valign: "middle" });
    return;
  }
  s.addImage({ path: IMG(file), x, y, w, h, altText: alt, objectName: name("Picture") });
  if (frame) s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { type: "none" }, line: { color: frame, width: 0.75 }, objectName: name("Frame") });
}
/** Fit an image of pw x ph pixels into a box, keeping its aspect ratio. */
function fit(pw, ph, x, y, w, h, align = "center") {
  const r = pw / ph;
  let fw = w, fh = w / r;
  if (fh > h) { fh = h; fw = h * r; }
  return [align === "left" ? x : x + (w - fw) / 2, y, fw, fh];
}
function caption(s, text, x, y, w, h = 0.45, color = MUTED) {
  txt(s, text, { x, y, w, h, fontSize: 10.5, color });
}
function lead(s, text, o = {}) {
  txt(s, text, { x: L, y: 1.42, w: 10.5, h: 0.4, fontSize: 15, color: MUTED, ...o });
}
/** The motif: a rubber review stamp. Swap for the product's own metaphor if it has one. */
function stamp(s, text, x, y, w, h, color, o = {}) {
  const rotate = o.rotate ?? -6;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06, rotate, fill: o.fill ? { color: o.fill } : { type: "none" }, line: { color, width: 2.25 }, objectName: name("Stamp") });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.05, y: y + 0.05, w: w - 0.1, h: h - 0.1, rectRadius: 0.05, rotate, fill: { type: "none" }, line: { color, width: 0.75 }, objectName: name("Stamp") });
  s.addText(text, { x, y, w, h, rotate, margin: 0, align: "center", valign: "middle", fontFace: HEAD, bold: true, fontSize: o.fontSize ?? 16, color, charSpacing: o.charSpacing ?? 3, isTextBox: true, objectName: name("Stamp text") });
}
/** Small status pill: tinted fill, coloured text. */
function chip(s, text, x, y, color, w) {
  const cw = w ?? 0.24 + text.length * 0.085;
  s.addText(text, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.12, x, y, w: cw, h: 0.3, fill: { color, transparency: 88 }, line: { type: "none" }, margin: 0, align: "center", valign: "middle", fontSize: 10.5, bold: true, color, objectName: name("Chip") });
  return cw;
}
/** Table with an ink header rule and hairlines between rows. colors maps a cell value to a colour, e.g. {Missing: BAD}. */
function ruledTable(s, header, rows, o) {
  const { x, y, colW, fontSize = 12.5, rowH = 0.42, colors = {}, boldCol = -1, boldColor = INK } = o;
  const cell = (t, opt) => ({ text: t, options: { fontSize, color: INK, valign: "middle", margin: [0.04, 0.12, 0.04, 0], ...opt } });
  const none = { type: "none" };
  const head = header.map((h) => cell(h, { bold: true, fontSize: fontSize - 1.5, color: MUTED, border: [none, none, { type: "solid", pt: 1, color: HEX.dk1 }, none] }));
  const body = rows.map((r) => r.map((t, i) => {
    const c = colors[t];
    return cell(t, { color: c || (i === boldCol ? boldColor : INK), bold: !!c || i === boldCol, border: [none, none, { type: "solid", pt: 0.75, color: HEX.accent4 }, none] });
  }));
  s.addTable([head, ...body], { x, y, w: colW.reduce((a, b) => a + b, 0), colW, rowH: [0.38, ...body.map(() => rowH)], objectName: name("Table") });
}
/** List drawn as ruled rows: bold heading, one or two muted sentences. Never bullets. */
function ruledList(s, items, o) {
  const { x, y, w, step, headSize = 15, bodySize = 13, headColor = INK } = o;
  items.forEach(([h, b], i) => {
    const yy = y + i * step;
    rule(s, x, yy, w);
    txt(s, h, { x, y: yy + 0.13, w, h: 0.32, fontSize: headSize, bold: true, color: headColor });
    txt(s, b, { x, y: yy + 0.46, w, h: step - 0.5, fontSize: bodySize, color: MUTED, lineSpacingMultiple: 1.05 });
  });
  rule(s, x, y + items.length * step, w);
}
/** Numbered rows: big accent number, bold heading, explanation to the right. */
function numberedRows(s, rows, o) {
  const { y, step, headW = 4.1, numColor = ACCENT, headSize = 16, bodySize = 13.5, w = W } = o;
  rows.forEach(([h, b], i) => {
    const yy = y + i * step;
    rule(s, L, yy, w);
    txt(s, String(i + 1), { x: L, y: yy + 0.14, w: 0.5, h: 0.5, fontSize: 24, fontFace: HEAD, color: numColor });
    txt(s, h, { x: L + 0.6, y: yy + 0.18, w: headW, h: step - 0.25, fontSize: headSize, bold: true });
    txt(s, b, { x: L + 0.8 + headW, y: yy + 0.19, w: w - 0.8 - headW, h: step - 0.25, fontSize: bodySize, color: MUTED, lineSpacingMultiple: 1.05 });
  });
  rule(s, L, y + rows.length * step, w);
}
/** Big number, unit, one line of what it means. */
function stat(s, big, unit, body, x, y, color = ACCENT, size = 46) {
  txt(s, big, { x, y, w: 2.6, h: 0.85, fontSize: size, fontFace: HEAD, color });
  txt(s, unit, { x: x + 2.7, y: y + 0.1, w: 3, h: 0.3, fontSize: 15, bold: true });
  txt(s, body, { x: x + 2.7, y: y + 0.45, w: 3.0, h: 0.8, fontSize: 12, color: MUTED });
}
/** Diagram slide: the tinted sketch left (8.75 in wide), three notes right, a caption saying what runs today. */
function diagramSlide(sectionKey, title, file, pw, ph, alt, cap, notesList, notes) {
  const s = content(sectionKey, title, notes);
  const [x, y, w, h] = fit(pw, ph, L - 0.15, 1.5, 8.75, 4.85, "left");
  picture(s, "diagrams/" + file, x, y, w, h, alt, null);
  caption(s, cap, L, Math.min(y + h + 0.1, 6.35), 8.4, 0.5);
  const rx = 9.75, rw = R - rx;
  ruledList(s, notesList, { x: rx, y: 1.55, w: rw, step: 5.2 / notesList.length, headSize: 14, bodySize: 12 });
  return s;
}
/** Numbered steps across the slide with arrows between them. */
function pipeline(s, steps, y = 2.15) {
  const gap = 0.22, cw = (W - gap * (steps.length - 1)) / steps.length;
  steps.forEach(([h, b], i) => {
    const x = L + i * (cw + gap);
    txt(s, String(i + 1), { x, y, w: 0.6, h: 0.6, fontSize: 30, fontFace: HEAD, color: ACCENT });
    if (i < steps.length - 1) s.addShape(pres.shapes.LINE, { x: x + 0.55, y: y + 0.3, w: cw - 0.45, h: 0, line: { color: RULE, width: 1.25, endArrowType: "triangle" }, objectName: name("Arrow") });
    txt(s, h, { x, y: y + 0.75, w: cw - 0.1, h: 0.4, fontSize: 17, fontFace: HEAD });
    txt(s, b, { x, y: y + 1.25, w: cw - 0.15, h: 2.0, fontSize: 12.5, color: MUTED, lineSpacingMultiple: 1.1 });
  });
}

// ---------- 4. Slides ----------
const pngSize = (file) => { const b = fs.readFileSync(IMG(file)); return [b.readUInt32BE(16), b.readUInt32BE(20)]; };

// 1. Cover
{
  const s = newSlide("Dark", SECTION.open);
  s.addNotes("Good morning. We are team Dharatal. Dharatal helps an NHAI reviewing officer appraise a National Highway DPR. It reads every volume of a submission and tests every claim three ways: against the DPR itself, against the IRC and MoRTH codes, and against the ground. Every finding carries the page, the value and the clause, and nothing leaves the tool until the officer accepts it. In this deck we answer five questions in order: the problem, why it matters, how it works, whether it works, and how it gets adopted.");
  txt(s, CFG.event, { x: L, y: 0.6, w: 9, h: 0.3, fontSize: 10.5, bold: true, color: ACCENT2, charSpacing: 2 });
  txt(s, CFG.product, { x: L, y: 1.3, w: 6, h: 1.1, fontSize: 60, fontFace: HEAD, color: PAPER });
  txt(s, CFG.tagline, { x: L, y: 2.45, w: 5.9, h: 0.6, fontSize: 25, fontFace: HEAD, color: ACCENT2 });
  txt(s, CFG.pitch, { x: L, y: 3.25, w: 5.5, h: 1.5, fontSize: 14.5, color: DARK.soft, lineSpacingMultiple: 1.15 });
  txt(s, CFG.creed, { x: L, y: 4.85, w: 5.8, h: 0.35, fontSize: 14, bold: true, color: PAPER });
  txt(s, CFG.team, { x: L, y: 5.55, w: 5.5, h: 0.3, fontSize: 13, color: PAPER });
  txt(s, "Vellore Institute of Technology", { x: L, y: 5.9, w: 5.5, h: 0.3, fontSize: 11, color: DARK.soft });
  txt(s, `${CFG.live}     ${CFG.repo}`, { x: L, y: 6.4, w: 6.5, h: 0.3, fontSize: 11, color: DARK.soft });
  const [x, y, w, h] = fit(1440, 900, 6.75, 1.3, 5.88, 4.4, "left");
  picture(s, "hero.png", x, y, w, h, "Dharatal home page with a demo review card: 5 critical, 56 major, 11 minor and 4 advisory findings", DARK.line);
  stamp(s, "FOR THE OFFICER", x - 0.35, y + h - 0.55, 2.6, 0.62, ACCENT2, { fill: INK, fontSize: 14 });
  caption(s, `The live home page with the demo review. ${CFG.synthetic}`, x, y + h + 0.18, w, 0.5, DARK.soft);
}

// 2. Agenda
{
  const s = content("open", "Five questions, answered in order", "The deck follows the questions behind NHAI's four criteria. The problem and why it matters set up innovation. How it works and whether it works answer feasibility. Adoption and the roadmap answer scalability and sustainability. The documents behind every slide are in the submission: the proposal, the technical documentation, the sample outputs and the source.");
  lead(s, "Mapped to the notice's criteria: innovation 30, feasibility 30, scalability and sustainability 20, presentation 20.");
  const cards = [
    ["What is the problem?", "Review is manual and sample-based; errors surface at construction.", "slides 3 to 4"],
    ["Why does it matter?", "Consultant ratings and penalties hang on DPR quality; one gap no tool closes.", "slides 5 to 6"],
    ["How does it work?", "Read, extract, check three ways, report with evidence. Five diagrams.", "slides 7 to 13"],
    ["Does it work?", "256 of 256 planted errors, no false alarm; the NHAI sample read end to end.", "slides 14 to 16"],
    ["How is it adopted?", "Pilot, consultant self-check, Data Lake and GatiShakti, limits named.", "slides 17 to 19"],
  ];
  const gap = 0.25, cw = (W - gap * 4) / 5, cy = 2.2, ch = 4.3;
  cards.forEach(([q, a, where], i) => {
    const x = L + i * (cw + gap);
    panel(s, x, cy, cw, ch);
    txt(s, String(i + 1).padStart(2, "0"), { x: x + 0.22, y: cy + 0.22, w: 1.2, h: 0.7, fontSize: 36, fontFace: HEAD, color: ACCENT });
    txt(s, q, { x: x + 0.22, y: cy + 1.1, w: cw - 0.4, h: 1.0, fontSize: 16, fontFace: HEAD });
    txt(s, a, { x: x + 0.22, y: cy + 2.15, w: cw - 0.4, h: 1.5, fontSize: 12.5, color: MUTED, lineSpacingMultiple: 1.08 });
    txt(s, where, { x: x + 0.22, y: cy + ch - 0.45, w: cw - 0.4, h: 0.3, fontSize: 11, color: ACCENT, bold: true });
  });
}

// 3. The officer's question
{
  const s = newSlide("Dark", SECTION.p1);
  s.addNotes("This is the question an appraisal committee would like to ask about every DPR: has every row been checked? Today the honest answer is no. A DPR runs to thousands of pages, so the officer checks a sample, by hand, under workload. Dharatal gives each row one of four honest answers: it agrees, it does not match another volume, it is missing from the DPR, or the tool could not read it. The last one matters: a check that saw nothing is never reported as passed.");
  txt(s, SECTION.p1.toUpperCase(), { x: L, y: 0.6, w: 6, h: 0.3, fontSize: 10.5, bold: true, color: ACCENT2, charSpacing: 2 });
  txt(s, "“Has every row of this DPR been checked?”", { x: L, y: 1.55, w: 7.6, h: 2.6, fontSize: 44, fontFace: HEAD, color: PAPER, lineSpacingMultiple: 0.95 });
  txt(s, "Today: a sample, by hand, by one officer under workload. Thousands of pages of reports, schedules, drawings and estimates.", { x: L, y: 4.45, w: 7.0, h: 1.2, fontSize: 18, color: DARK.soft, lineSpacingMultiple: 1.15 });
  [["AGREES", DARK.good], ["DOES NOT MATCH", DARK.warn], ["NOT IN THE DPR", DARK.bad], ["NOT READ", DARK.info]]
    .forEach(([t, c], i) => stamp(s, t, 9.15, 1.45 + i * 1.08, 3.2, 0.72, c, { rotate: i % 2 ? 4 : -4, fontSize: 16 }));
}

// 4. Why today fails
{
  const s = content("p1", "Three ways a DPR error reaches construction", "The notice names these three failures. First, the volume cannot be examined in full, so review samples. Second, the quality of observations depends on who reviews and how busy they are. Third, quantities and costs are checked on a sample, so a duplicated item or a wrong total surfaces only when the contractor builds. And there is a fourth gap: if the survey missed a stream, every volume agrees with every other and all are wrong together. No comparison of documents can see that.");
  const cols = [
    ["Review is sample-based", "Several thousand pages per DPR. The officer reads a sample of tables; the rest is taken on trust.", "Coverage"],
    ["It depends on the officer", "The same DPR gets different observations from different officers, and code clauses are checked from memory.", "Consistency"],
    ["Errors surface at execution", "A wrong span, a duplicated BOQ item or a missing culvert becomes a change of scope, a cost variation or a dispute.", "Cost"],
  ];
  const gap = 0.35, cw = (W - gap * 2) / 3, cy = 1.65, ch = 4.0;
  cols.forEach(([h, b, tag], i) => {
    const x = L + i * (cw + gap);
    panel(s, x, cy, cw, ch);
    s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: cy + 0.3, w: 0.62, h: 0.62, fill: { color: ACCENT }, line: { type: "none" }, objectName: name("Badge") });
    txt(s, String(i + 1), { x: x + 0.3, y: cy + 0.3, w: 0.62, h: 0.62, fontSize: 20, fontFace: HEAD, color: PAPER, align: "center", valign: "middle" });
    txt(s, h, { x: x + 0.3, y: cy + 1.1, w: cw - 0.6, h: 0.8, fontSize: 18, fontFace: HEAD });
    txt(s, b, { x: x + 0.3, y: cy + 2.0, w: cw - 0.6, h: 1.4, fontSize: 13.5, color: MUTED, lineSpacingMultiple: 1.1 });
    chip(s, tag, x + 0.3, cy + ch - 0.55, ACCENT);
  });
  txt(s, [{ text: "And one gap no document check closes: ", options: { bold: true } }, { text: "if the survey missed a stream, every volume agrees and all are wrong.", options: { color: MUTED } }], { x: L, y: 5.95, w: W, h: 0.45, fontSize: 14 });
  caption(s, "Source: NHAI public notice, Hackathon 8.0, details of problem statement.", L, 6.45, W, 0.3);
}

// 5. Why it matters
{
  const s = content("p2", "DPR quality now decides a consultant's next award", "Two numbers show the weight NHAI already gives DPR quality. It has published ratings for 56 DPR consultants on a 100-point scale, meant to influence future awards. Its 2025 policy allows fines of up to 40 lakh rupees and debarment of up to two years for consultant lapses. A tool that shows every error with its evidence protects both sides: the officer catches errors earlier, and the consultant can fix them before submitting.");
  [["56", "consultants rated", "on a 100-point scale, to influence future awards"], ["₹40 lakh", "fine, 2-year debarment", "the most a consultant firm faces under the 2025 policy"]].forEach(([big, unit, body], i) => {
    const y = 1.6 + i * 2.1;
    txt(s, [{ text: big, options: { fontSize: 60, fontFace: HEAD, bold: true, color: ACCENT } }], { x: L, y, w: 5, h: 1.0 });
    txt(s, unit, { x: L, y: y + 1.0, w: 4.9, h: 0.35, fontSize: 16, bold: true });
    txt(s, body, { x: L, y: y + 1.35, w: 4.9, h: 0.35, fontSize: 12.5, color: MUTED });
  });
  caption(s, "Sources: Devdiscourse on NHAI consultant ratings; India Infra Hub on the 2025 NHAI penalty policy. Links in the proposal, references 2 and 3.", L, 5.95, 4.9, 0.6);
  vrule(s, 5.9, 1.6, 4.9);
  ruledList(s, [
    ["Change of scope", "An omitted structure costs a schedule row at DPR stage and a change of scope at construction."],
    ["Cost variation", "A total typed over a formula or a duplicated item moves the estimate by crores."],
    ["Payment by checklist", "DPR contracts pay against an eight-stage checklist; technical schedules are stage 5."],
    ["A known failure", "CAG found rural roads built without the cross-drainage they needed (not NH; same kind of error)."],
  ], { x: 6.3, y: 1.6, w: R - 6.3, step: 1.22 });
}

// 6. What is different
{
  const s = content("p2", "Every tool checks the DPR against itself. We add the ground.", "We read eight public repositories built for this problem statement on 9 December. All keep numbers in code, cite evidence and keep the officer in the loop. That is the entry ticket. None checks the DPR against the ground. Dharatal lays the submitted alignment over map features and asks whether every river, railway and classified road it crosses has a structure in the DPR. That fits NHAI directly: the notice invites GIS providers, and PM GatiShakti already holds the authoritative layers.");
  ruledTable(s, ["Need", "Manual review", "8 public entries read", CFG.product], [
    ["Every row of every table examined", "No", "Yes", "Yes"],
    ["Evidence: page, row, value, clause", "Partly", "Yes", "Yes"],
    ["Code limits with clause and status", "Partly", "Yes", "Yes"],
    ["Resubmission: resolved, open, new", "Partly", "Partly", "Yes"],
    ["Against the ground: crossings, forest", "No", "No", "Yes"],
  ], { x: L, y: 1.6, colW: [4.6, 2.3, 2.6, W - 9.5], rowH: 0.5, colors: { Yes: GOOD, No: BAD, Partly: WARN } });
  panel(s, L, 4.85, W, 1.55);
  txt(s, [{ text: "Why it fits NHAI.  ", options: { bold: true, color: INK } }, { text: "The notice invites GIS technology providers by name. The checks run on an air-gapped machine with no licence fee. Rules are YAML that an engineer edits, and the ground layer can come from PM GatiShakti in place of open map data.", options: { color: MUTED } }], { x: L + 0.3, y: 4.85, w: W - 0.6, h: 1.55, fontSize: 14, valign: "middle" });
  caption(s, "Source: docs/RESEARCH.md section 3 (eight repositories, read 9 December 2026). Not a ranking.", L, 6.5, W, 0.3);
}

// 7. How it works
{
  const s = content("p3", "How Dharatal reviews a DPR, in six steps", "Six steps. Read every file with the position of every word. Extract tables into records that remember their file, page, table, row and cell. Align existing and design chainage so two schedules are compared at the same place. Run 83 checks. Lay the alignment on the ground and match every crossing to a structure. Report each observation with evidence, requirement, severity and action. All six are code. A language model is optional and only words, translates or reads scanned pages, and its output is rejected if a number changes.");
  lead(s, "All six steps are code. A language model is optional and only words, translates or reads scans.");
  pipeline(s, [
    ["Read", "PDF, XLSX, PPTX, KMZ; drawings as words with their place."],
    ["Extract", "Records keep file, page, table, row and cell."],
    ["Align", "Existing and design chainage converted."],
    ["Check", "83 checks against the DPR, codes and ground."],
    ["Locate", "Every crossing matched to a structure."],
    ["Report", "Evidence, clause, severity, action."],
  ]);
  panel(s, L, 5.55, W, 0.95);
  txt(s, [{ text: "Then the officer decides.  ", options: { bold: true, color: INK } }, { text: "Accept, reject with a remark, or refer. The letter, note for approval and site sheet go out with the accepted findings only.", options: { color: MUTED } }], { x: L + 0.3, y: 5.55, w: W - 0.6, h: 0.95, fontSize: 13.5, valign: "middle" });
}

// 8. The 83 checks
{
  const s = content("p3", "83 checks, each with the clause it relies on", "Here are the check families and how they map to the five areas of the notice. Cross-document checks answer area three, technical schedule validation. Code checks answer area two. Completeness and arithmetic answer area four. The ground checks go beyond the notice. Each check counts what it examined, so the coverage statement can say exactly what was and was not checked.");
  ruledTable(s, ["Family", "Checks", "What it tests", "Example finding (synthetic)"], [
    ["Cross-document, take-off, land", "14", "Schedules vs report, drawings, estimate, slide deck; pavement quantities; right of way", "LVUP at 17+512 in Schedule B, not in the Main Report"],
    ["Code compliance", "42", "Geometry, structures, pavement, traffic, junctions, hydrology, EIRR against IRC and MoRTH", "VUP clearance 5.0 m, IRC:SP:84 needs 5.5 m"],
    ["Arithmetic and workbook", "13", "Stretch sums, totals, quantity x rate, duplicates, typed totals over formulas", "BOQ amount is not quantity x rate"],
    ["Completeness", "5", "Volumes, chapters, blank cells, placeholders, unread pages", "A required volume or chapter is missing"],
    ["Against the ground", "9", "Crossings, forest, protected areas, water bodies, alignment length", "River at 51+308, no structure within 150 m"],
  ], { x: L, y: 1.6, colW: [2.75, 0.9, 4.6, W - 8.25], rowH: 0.72, fontSize: 12, boldCol: 0 });
  caption(s, "Counts from samples/result.json (check registry). Code compliance: GEO 13, STR 8, TR 7, PAR 4, EC 3, PV 2, MO 2, JN 1, HY 1, EN 1.", L, 6.35, W, 0.4);
}

// 9-13. The five architecture diagrams
const DIAGRAMS = [
  ["architecture.png", "The key parts, following one review", "Architecture: officer, workbench, API, readers, records, checks, observations, store, exports; optional Neo4j, Sarvam and map server",
    "Today: all of this runs as one Render service. Dashed boxes are optional; the checks run without them.",
    [["One image, one process", "Engine, API and workbench ship together; SQLite holds projects, decisions and the log."], ["Provenance travels", "Every record keeps file, page, table, row and cell, so a finding can open its page."], ["Optional services", "Neo4j, Sarvam and the map server add features; a failure never stops a review."]],
    "Follow one review. The officer uploads in the workbench, the API starts the pipeline, readers turn files into records with their source, and the 83 checks produce observations that go back to the store and out as exports. Rule packs are YAML beside the checks. The dashed services on the right are optional: the review graph, Indian languages and the map server. Without them every check still runs."],
  ["user-interaction.png", "Officer decides; consultant replies; nothing auto-issues", "User interaction: officer lane, consultant lane, approving officer and site engineer lane",
    "Today: every step runs in the workbench. The consultant's self-check is optional and available now.",
    [["Officer in five steps", "Upload, read by severity, open the evidence, decide, issue a numbered letter."], ["Consultant closes the loop", "Replies in the register; on resubmission each 'complied' is re-checked."], ["Outputs for others", "Note for approval, site sheet for ground findings, KML and webhooks."]],
    "Three lanes. The officer uploads, reads findings by severity or chainage, opens the cited page, decides and issues. The consultant replies in the register and resubmits; Dharatal sorts the findings into resolved, still open and new, and lists every reply of complied that the checks still find. The approving officer gets a one-page note, and the site engineer gets a sheet for the ground findings."],
  ["deployment.png", "From a pull request to the live site, gated by the benchmark", "Deployment workflow: push, pull request, four CI jobs, decision, merge, Render Blueprint, live site",
    "Today: steps 1 to 6 run for every change. Dashed: Compose on one machine, and a planned offline NHAI server.",
    [["Four CI jobs", "Engine tests and benchmark, web lint and build, Docker image with health check, Playwright end to end."], ["Benchmark is a gate", "A change that loses a planted error or adds a false alarm does not merge."], ["Runs offline", "The same image runs with Compose; the checks need no outside service."]],
    "Every change is a pull request. CI runs four jobs: the engine tests with the seeded-error benchmark, the web lint and build, the Docker image with a health check, and Playwright against the real server. Only when all are green does it merge to main, and the Render Blueprint deploys the web service and a private Neo4j. The same image runs with Docker Compose on one machine, which is how an NHAI server without internet would run it."],
  ["scaling.png", "How it scales: one DPR per job, workers in parallel", "Scaling: users, gateway, load balancer, stateless API, review queue, workers, PostgreSQL, object storage, Neo4j",
    "Today: one service with SQLite and a background job per review. Dashed: the plan for many offices.",
    [["Reviews are independent", "No review depends on another, so workers scale with the number of submissions."], ["CPU only", "No GPU; a real DPR of about 650 pages took about 100 s on a laptop."], ["Rules from Git", "Workers load dated, versioned rule packs; a new circular is a data change."]],
    "Today Dharatal is one service with SQLite, and a review runs as a background job. For many offices the plan is the usual one: NHAI single sign-on in front, a load balancer, stateless API replicas, a queue with one job per submission, and workers that each review one DPR. Results go to PostgreSQL and object storage; the graph is a projection that can be rebuilt any time. No GPU is needed."],
  ["monitoring.png", "What is watched, and who is told", "Monitoring: health, coverage, officer agreement, proof benchmark, decision log, logs; dashboards; planned alerts",
    "Solid: measured and shown today. Dashed: planned alerting on the same signals.",
    [["Quality is measured", "Officer agreement per check gives precision from real decisions."], ["Coverage is honest", "Unread pages or a check that examined nothing are shown, never hidden."], ["Tampering shows", "The hash chain over decisions is verified on the project page."]],
    "Six signals are measured today: service health, the coverage of each review, officer agreement per check, the proof benchmark, the decision log's hash chain, and server logs with review time. The Services, Proof and Dashboard pages show them. The plan adds metrics and alerts on the same signals, so that a falling precision reaches the rule-pack owner and unread pages reach the officer."],
];
DIAGRAMS.forEach(([file, title, alt, cap, notesList, notes]) => {
  const [pw, ph] = pngSize("diagrams/" + file);
  diagramSlide("p3", title, file, pw, ph, alt, cap, notesList, notes);
});

// 14. Worked case
{
  const s = content("p4", "Three findings, three kinds of proof", "Three critical findings from the synthetic demo package. The first is cross-document: Schedule B lists a light vehicular underpass at 17+512 that the Main Report does not have. The second is a code check: a vehicular underpass with 5.0 m clearance against 5.5 m in IRC SP 84. The third is the ground: the alignment crosses a river at 51+308 and the nearest structure is 492 m away. Dharatal prices it at the DPR's own rates: 6.46 to 20.55 crore rupees.");
  const cases = [
    ["Against itself · XD-02", "Schedule B, page 3, row 4 lists an LVUP at 17+512. The Main Report's Table 6.4 lists 7 underpasses, none within 300 m.", "NOT IN REPORT", BAD],
    ["Against the codes · STR-01", "Schedule B gives 5.0 m vertical clearance for the VUP at 5+293. IRC:SP:84-2019 requires 5.5 m.", "BELOW 5.5 M", BAD],
    ["Against the ground · GT-01", "A river crosses the alignment at 51+308; the nearest structure is 492 m away. At the DPR's own rates: ₹6.46 to 20.55 crore.", "NO STRUCTURE", BAD],
  ];
  const gap = 0.3, cw = (W - gap * 2) / 3;
  cases.forEach(([h, b, ans, col], i) => {
    const x = L + i * (cw + gap);
    panel(s, x, 1.65, cw, 3.35);
    txt(s, h, { x: x + 0.3, y: 1.85, w: cw - 0.6, h: 0.4, fontSize: 16, fontFace: HEAD });
    txt(s, b, { x: x + 0.3, y: 2.35, w: cw - 0.6, h: 1.5, fontSize: 13, color: MUTED, lineSpacingMultiple: 1.08 });
    stamp(s, ans, x + 0.3, 4.05, 2.6, 0.62, col, { fontSize: 14 });
  });
  ruledList(s, [["Each one opens its page", "The workbench shows the cited PDF page with the row outlined, and the officer accepts, rejects with a remark, or refers."]], { x: L, y: 5.25, w: W, step: 0.95 });
  caption(s, `From samples/result.json. ${CFG.synthetic}`, L, 6.4, W, 0.3);
}

// 15. Results
{
  const s = content("p4", "256 planted errors: all found, no false alarm", "On four synthetic packages with 64 planted errors each, Dharatal found all 256, each with evidence in the document that holds the error, and raised nothing on the four clean packages. Each review takes about a second. The caveat: the generator and the checks were written by the same team, so this is an upper bound. On the real NHAI sample, which we may not publish, it read all 15 files end to end in about 100 seconds. Precision on real DPRs will come from officer decisions, which the workbench already records.");
  stat(s, "256/256", "planted errors found", "4 synthetic packages, 64 each; each cites the right document.", L, 1.55, GOOD, 38);
  stat(s, "0", "false alarms", "Observations on the 4 clean packages.", L, 3.05, GOOD);
  stat(s, "~1 s", "per synthetic review", "9 files, 537 to 560 records, about 2,000 items.", L, 4.55);
  const cx = 6.75, cw = R - cx;
  s.addChart(pres.charts.BAR, [
    { name: "Observations", labels: ["Code", "Cross-document", "Arithmetic", "Ground", "Completeness"], values: [29, 26, 11, 8, 4] },
  ], {
    x: cx, y: 1.45, w: cw, h: 2.75, barDir: "col", barGapWidthPct: 60, chartColors: [HEX.accent1],
    showTitle: true, title: "One synthetic review: 78 observations by kind", titleFontSize: 12, titleColor: HEX.dk2, titleFontFace: THEME.bodyFontFace,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelColor: HEX.dk1, dataLabelFontFace: THEME.bodyFontFace, dataLabelFormatCode: "0",
    catAxisLabelColor: HEX.dk2, catAxisLabelFontSize: 10.5, catAxisLabelFontFace: THEME.bodyFontFace, catAxisLineShow: false,
    valAxisHidden: true, valAxisMaxVal: 35, valAxisMinVal: 0, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, objectName: name("Chart"),
  });
  ruledTable(s, ["NHAI sample DPR (local only)", "Result"], [
    ["Files read", "15 of 15 (PDF, XLSX, PPTX, KMZ)"], ["PDF pages, slides, worksheets", "about 650, 39, 84"],
    ["Records, items examined", "about 3,800 and 9,400"], ["Time on a laptop", "about 100 s"],
  ], { x: cx, y: 4.35, colW: [2.9, cw - 2.9], fontSize: 11.5, rowH: 0.34 });
  caption(s, "Synthetic benchmark is an upper bound: generator and checks share authors. No finding from the NHAI sample is published.", L, 6.25, 5.8, 0.5);
}

// 16. Demo
{
  const s = content("p4", "Live demo: what you will see", "The demo runs on the live site with the synthetic package. Open the dashboard, open a critical finding and see the cited page with the row outlined, switch to the corridor map and see the red ring where the river has no structure, accept or reject a finding, compare R1 with the resubmission R2, and open Proof to see the benchmark run on the server. If the network fails, the same demo runs offline from two commands.");
  const steps = [
    ["Open the live dashboard", "Findings by severity, the review clock, what waits for a decision."],
    ["Open a critical finding", "The cited page opens with the row outlined, beside the clause."],
    ["Open the corridor map", "A red ring marks the crossing with no structure."],
    ["Decide", "Accept, reject with a remark, or refer; the log is hash-chained."],
    ["Compare R1 with R2", "Resolved, still open and new, with decisions carried over."],
    ["Open Proof", "The benchmark runs on the server: 256 of 256, per check."],
  ];
  steps.forEach(([h, b], i) => {
    const y = 1.55 + i * 0.8;
    rule(s, L, y, 5.4);
    txt(s, String(i + 1), { x: L, y: y + 0.12, w: 0.4, h: 0.4, fontSize: 18, fontFace: HEAD, color: ACCENT });
    txt(s, h, { x: L + 0.5, y: y + 0.1, w: 4.9, h: 0.3, fontSize: 14.5, bold: true });
    txt(s, b, { x: L + 0.5, y: y + 0.4, w: 4.9, h: 0.35, fontSize: 12, color: MUTED });
  });
  rule(s, L, 1.55 + 6 * 0.8, 5.4);
  const [x, y, w, h] = fit(1440, 900, 6.5, 1.55, R - 6.5, 3.85, "left");
  picture(s, "dashboard.png", x, y, w, h, "Dashboard of the demo review with stages from submitted to compliance");
  panel(s, x, y + h + 0.2, w, 0.75);
  txt(s, [{ text: "Backup plan: ", options: { bold: true, color: INK } }, { text: "dharatal synth, then dharatal review, on a laptop with no network.", options: { color: MUTED } }], { x: x + 0.25, y: y + h + 0.2, w: w - 0.5, h: 0.75, fontSize: 12.5, valign: "middle" });
}

// 17. Who uses it
{
  const s = content("p5", "Who uses it, and the moment they need it", "The reviewing officer in a PIU or Regional Office uses it when a draft or final DPR arrives. The appraisal committee uses the note for approval before its meeting. The consultant uses the same checks before submitting, which matters most for adoption: a tool only the reviewer holds finds errors after they are made, a tool both sides hold stops them being submitted. Other road agencies use the same IRC family of codes, so a rule pack per agency covers the differences.");
  ruledList(s, [
    ["Reviewing officer (PIU, RO)", "A ranked register in minutes, the page behind every finding one click away."],
    ["Appraisal committee", "Critical findings first, and what changed since the last revision."],
    ["DPR consultant", "The same checks as a self-check, before the Authority sees the DPR."],
  ], { x: L, y: 1.6, w: 5.6, step: 1.45 });
  ruledList(s, [
    ["A DPR arrives", "First-pass review of every volume and every resubmission."],
    ["Before appraisal", "Note for approval and the site sheet for ground findings."],
    ["Other agencies", "State PWDs, NHIDCL, BRO, PMGSY: same IRC codes, their own rule pack."],
  ], { x: 6.95, y: 1.6, w: R - 6.95, step: 1.45 });
}

// 18. Adoption and roadmap
{
  const s = content("p5", "Pilot in one office, then the whole submission flow", "Adoption in three steps. Land: a shadow pilot in one Regional Office on DPRs whose manual review comments are known, which measures precision and recall honestly. Expand: ask consultants to attach the self-check report to each submission. Connect: Data Lake triggers a review on submission, PM GatiShakti supplies the ground layer, and Parivesh and Bhoomirashi check clearances and land. The north star is the share of observations that officers accept.");
  [["Land", "Shadow pilot in one Regional Office on past DPRs with known review comments."], ["Expand", "Consultant self-check report attached to every submission."], ["Connect", "Data Lake triggers reviews; GatiShakti, Parivesh and Bhoomirashi layers."]].forEach(([h, b], i) => {
    const cw = (W - 0.6) / 3, x = L + i * (cw + 0.3);
    panel(s, x, 1.6, cw, 1.9);
    txt(s, h, { x: x + 0.3, y: 1.8, w: cw - 0.6, h: 0.4, fontSize: 18, fontFace: HEAD, color: ACCENT });
    txt(s, b, { x: x + 0.3, y: 2.3, w: cw - 0.6, h: 1.0, fontSize: 13, color: MUTED });
  });
  rule(s, L, 4.6, W, INK, 1.25);
  [["Now", "Live prototype; 83 checks; NHAI sample read end to end."], ["+1 month", "Calibrate on DPRs from more consultants; verify clauses."], ["+3 months", "OCR and layout models; GatiShakti ground layer."], ["+6 months", "Data Lake link, single sign-on, pilot report."]].forEach(([t, m], i) => {
    const x = L + i * (W / 4);
    s.addShape(pres.shapes.OVAL, { x: x - 0.09, y: 4.51, w: 0.18, h: 0.18, fill: { color: ACCENT }, line: { type: "none" }, objectName: name("Dot") });
    txt(s, t, { x, y: 4.8, w: W / 4 - 0.3, h: 0.3, fontSize: 14, bold: true });
    txt(s, m, { x, y: 5.15, w: W / 4 - 0.3, h: 0.8, fontSize: 12.5, color: MUTED });
  });
  txt(s, [{ text: "North star: ", options: { bold: true } }, { text: "the share of observations officers accept, per check and per consultant template.", options: { color: MUTED } }], { x: L, y: 6.2, w: W, h: 0.4, fontSize: 13.5 });
}

// 19. Limits and next
{
  const s = content("p5", "What it does not do yet, and what comes next", "We name the limits before you do. It was calibrated on one real DPR, so other consultants' layouts will need vocabulary additions. Drawings are read for their text, and about one box in three on a crowded sheet is missed, so a structure that seems absent from a drawing is not reported. Some clause numbers are marked to verify. Open map data can be wrong, so ground findings are leads for site checks. Next: more DPRs, OCR and layout models, authoritative layers, and rate checks.");
  txt(s, "Not yet", { x: L, y: 1.55, w: 5.6, h: 0.35, fontSize: 16, fontFace: HEAD, color: BAD });
  ruledList(s, [
    ["Calibrated on one real DPR", "Other consultants' layouts need additions to the editable header vocabulary."],
    ["Drawings read as text", "About one structure box in three on a crowded sheet is missed."],
    ["Clauses and map data", "Some clauses are marked to verify; ground findings are leads for site checks."],
  ], { x: L, y: 2.0, w: 5.6, step: 1.35 });
  txt(s, "Next", { x: 6.95, y: 1.55, w: 5.6, h: 0.35, fontSize: 16, fontFace: HEAD, color: GOOD });
  ruledList(s, [
    ["More DPRs, measured precision", "Past DPRs with known comments; precision from officer decisions."],
    ["OCR and layout models", "Scanned volumes, stamped drawings, levels from the profile band."],
    ["Authoritative layers and rates", "GatiShakti and Survey of India layers; BOQ rates against the SoR."],
  ], { x: 6.95, y: 2.0, w: R - 6.95, step: 1.35 });
}

// 20. Close
{
  const s = newSlide("Dark", SECTION.p5);
  s.addNotes("Please try it. Open the live site, choose Open the live dashboard, and click any critical finding: the page it came from opens with the row outlined. The code, the benchmark and every document are in the repository, and one script runs every check on your machine without any API key. Code finds, evidence shows, and the officer decides. Thank you. We are happy to take questions.");
  txt(s, "TRY IT", { x: L, y: 0.6, w: 4, h: 0.3, fontSize: 10.5, bold: true, color: ACCENT2, charSpacing: 2 });
  txt(s, `${CFG.live}`, { x: L, y: 1.3, w: 11, h: 1.0, fontSize: 48, fontFace: HEAD, color: PAPER });
  txt(s, "Choose Open the live dashboard, then click any critical finding: its page opens with the row outlined.", { x: L, y: 2.45, w: 8.6, h: 0.9, fontSize: 17, color: DARK.soft, lineSpacingMultiple: 1.15 });
  s.addShape(pres.shapes.LINE, { x: L, y: 3.75, w: W, h: 0, line: { color: DARK.line, width: 0.75 }, objectName: name("Rule") });
  [["Code", `${CFG.repo}\nEngine, workbench, tests, benchmark, docs.`], ["Run every check", "scripts/verify.sh\nNo API key needed."], ["For NHAI", "Concept note, technical documentation and sample outputs in the submission."]].forEach(([h, b], i) => {
    const cw = W / 3, x = L + i * cw;
    txt(s, h, { x, y: 4.0, w: cw - 0.3, h: 0.35, fontSize: 14, bold: true, color: ACCENT2 });
    txt(s, b, { x, y: 4.42, w: cw - 0.3, h: 1.1, fontSize: 12.5, color: PAPER, lineSpacingMultiple: 1.1 });
  });
  stamp(s, "CHECKED THREE WAYS", L, 5.75, 4.6, 0.7, ACCENT2, { rotate: -3, fontSize: 15, charSpacing: 2 });
  txt(s, "Thank you. Questions?", { x: R - 5, y: 5.9, w: 5, h: 0.6, fontSize: 26, fontFace: HEAD, color: PAPER, align: "right" });
  txt(s, `${CFG.team}   ·   ${CFG.synthetic}`, { x: L, y: 6.95, w: W, h: 0.3, fontSize: 9.5, color: DARK.soft });
}

// ---------- 5. Write, theme, fonts ----------
async function embedFonts(file) {
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  const faces = [
    ["Epilogue", "epilogue-regular.fntdata", "epilogue-bold.fntdata"],
    ["Golos Text", "golos-text-regular.fntdata", "golos-text-bold.fntdata"],
  ];
  let rels = await zip.file("ppt/_rels/presentation.xml.rels").async("string");
  let presXml = await zip.file("ppt/presentation.xml").async("string");
  let types = await zip.file("[Content_Types].xml").async("string");
  let list = "<p:embeddedFontLst>";
  let k = 0;
  for (const [face, regular, bold] of faces) {
    const ids = [regular, bold].map((f) => {
      k += 1;
      const id = `rIdEmbeddedFont${k}`;
      zip.file(`ppt/fonts/font${k}.fntdata`, fs.readFileSync(path.join(__dirname, "fonts", f)));
      rels = rels.replace("</Relationships>", `<Relationship Id="${id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font" Target="fonts/font${k}.fntdata"/></Relationships>`);
      return id;
    });
    list += `<p:embeddedFont><p:font typeface="${face}" pitchFamily="2" charset="0"/><p:regular r:id="${ids[0]}"/><p:bold r:id="${ids[1]}"/></p:embeddedFont>`;
  }
  list += "</p:embeddedFontLst>";
  if (!/<p:notesSz[^>]*\/>/.test(presXml)) throw new Error("embedFonts: no <p:notesSz/> in presentation.xml");
  presXml = presXml.replace(/(<p:notesSz[^>]*\/>)/, `$1${list}`).replace("<p:presentation ", '<p:presentation embedTrueTypeFonts="1" ');
  if (!types.includes('Extension="fntdata"')) types = types.replace("<Default ", '<Default Extension="fntdata" ContentType="application/x-fontdata"/><Default ');
  zip.file("ppt/_rels/presentation.xml.rels", rels);
  zip.file("ppt/presentation.xml", presXml);
  zip.file("[Content_Types].xml", types);
  const dirs = [];
  zip.forEach((p, f) => { if (f.dir) dirs.push(p); });
  dirs.forEach((p) => delete zip.files[p]);
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  await embedFonts(OUT);
  console.log("wrote", OUT, "slides:", pres.slides.length);
})();
