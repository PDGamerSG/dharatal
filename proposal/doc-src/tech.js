// Builds ../Dharatal_Technical_Documentation.docx from docs/TECHNICAL.md, in the same look as the proposal,
// with the hand-drawn diagrams in place of the ASCII sketch and an appendix of the architecture diagrams.
const L = require("./lib.js");
const {
  fs, path, Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, AlignmentType, WidthType, BorderStyle,
  LevelFormat, Footer, PageNumber, HeadingLevel, TableLayoutType,
  FONT, BODY, GREY, CONTENT_W, RULE_COLOUR, borders, runs, P, H1, H2, B, N, caption, spacer, table, diagram, ROOT,
} = L;

const OUT = path.join(__dirname, "..", "Dharatal_Technical_Documentation.docx");
const REPO = "https://github.com/PDGamerSG/dharatal/blob/main/";
const H3 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: runs(text) });

// Markdown links: external keep the URL, repository files point at GitHub.
function delink(text) {
  return text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (m, label, url) => {
    if (/^https?:/.test(url)) return `${label} (${url})`;
    if (url.startsWith("#")) return label;
    const file = path.normalize(path.join("docs", url.split("#")[0]));
    return `${label} (${REPO}${file})`;
  });
}
const codeBlock = (lines) => lines.map((l, i) => new Paragraph({
  children: [new TextRun({ text: l || " ", font: "Courier New", size: 15 })],
  spacing: { after: 0, line: 220 }, indent: { left: 240 }, keepNext: i < lines.length - 1,
}));

function convert(md, figures) {
  const out = [];
  const lines = md.split("\n");
  let i = 0, para = [], codeIndex = 0, listInstance = 0, inList = false;
  const flush = () => { if (para.length) { out.push(P(delink(para.join(" ")))); para = []; } };
  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith("```")) {
      flush();
      const block = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) block.push(lines[i++]);
      i++;
      const fig = figures[codeIndex++];
      if (fig === "skip") continue;
      if (fig) { out.push(diagram(fig.name, fig.width, fig.caption), caption(fig.caption)); continue; }
      out.push(...codeBlock(block), spacer(80));
      continue;
    }
    if (/^#{1,4} /.test(line)) {
      flush(); inList = false;
      const level = line.match(/^#+/)[0].length;
      const text = line.replace(/^#+ /, "");
      if (level === 1) { i++; continue; }
      out.push(level === 2 ? H1(text) : level === 3 ? H2(text) : H3(text));
      i++; continue;
    }
    if (line.startsWith("|")) {
      flush();
      const rows = [];
      while (i < lines.length && lines[i].startsWith("|")) rows.push(lines[i++]);
      const cells = rows.filter((r) => !/^\|[\s:|-]+\|$/.test(r.trim()))
        .map((r) => r.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => delink(c.trim().replace(/\\\|/g, "|"))));
      const n = cells[0].length;
      const lens = Array.from({ length: n }, (_, k) => Math.max(...cells.map((r) => (r[k] || "").length)));
      const widths = lens.map((x) => Math.max(14, Math.min(x, 90)));
      out.push(table(widths, cells[0], cells.slice(1).map((r) => r.slice(0, n))), spacer(80));
      continue;
    }
    const bullet = line.match(/^(\s*)[-*] (.*)$/);
    const num = line.match(/^(\s*)\d+\. (.*)$/);
    if (bullet || num) {
      flush();
      let text = (bullet || num)[2];
      i++;
      while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.) /.test(lines[i])) text += " " + lines[i++].trim();
      if (num && !inList) listInstance++;
      inList = !!num;
      out.push(bullet ? B(delink(text)) : new Paragraph({ numbering: { reference: "steps", level: 0, instance: listInstance },
        children: runs(delink(text)), spacing: { after: 50, line: 259 } }));
      continue;
    }
    if (!line.trim()) { flush(); i++; continue; }
    inList = false;
    para.push(line.trim());
    i++;
  }
  flush();
  return out;
}

const tech = fs.readFileSync(path.join(ROOT, "docs", "TECHNICAL.md"), "utf8");
const body = convert(tech, {
  0: { name: "architecture", width: 17, caption: "Figure 1. Architecture, following one review. Dashed: optional services; the checks run without them." },
});

const titleRow = (label, text) => new TableRow({
  cantSplit: true,
  children: [
    new TableCell({ width: { size: 2600, type: WidthType.DXA }, borders, margins: { top: 20, bottom: 20, left: 90, right: 90 },
      children: [new Paragraph({ children: [new TextRun({ text: label, bold: true, size: 19 })] })] }),
    new TableCell({ width: { size: CONTENT_W - 2600, type: WidthType.DXA }, borders, margins: { top: 20, bottom: 20, left: 90, right: 90 },
      children: [new Paragraph({ children: runs(text, { size: 19 }) })] }),
  ],
});
const titleBlock = [
  new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "NHAI Innovation Hackathon 8.0  |  Technical Documentation", size: 24 })], spacing: { after: 40 } }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Dharatal", size: 40, bold: true })], spacing: { after: 20 } }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Architecture, validation logic, accuracy, limitations and further development", size: 26 })], spacing: { after: 160 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: RULE_COLOUR, space: 6 } } }),
  new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: [2600, CONTENT_W - 2600], layout: TableLayoutType.FIXED,
    rows: [
      titleRow("Covers deliverable", "4. Technical documentation: solution architecture, validation logic, performance and accuracy assessment, limitations and potential for further development"),
      titleRow("Team", "Pallab Das, Aditya Arnav, Srirram (Vellore Institute of Technology)"),
      titleRow("Live prototype", "https://dharatal.pallabdas.me"),
      titleRow("Source code", "https://github.com/PDGamerSG/dharatal (this document is docs/TECHNICAL.md there)"),
      titleRow("Sections", "1 Architecture · 2 Validation logic · 3 Performance and accuracy · 4 Limitations · 5 Further development · 6 Running it · Appendix: user interaction, process flow, deployment, scaling, monitoring"),
    ],
  }),
  spacer(80),
];

const appendix = [
  H1("Appendix: architecture diagrams"),
  P("Every diagram marks what runs today and what is planned (dashed)."),
  diagram("user-interaction", 16.5, "User interaction"), caption("Figure A1. User interaction: officer, consultant, approving officer and site engineer."),
  diagram("process-flow", 16.5, "Process flow"), caption("Figure A2. Process flow from reading the files to issuing the letter."),
  diagram("deployment", 15, "Deployment workflow"), caption("Figure A3. Deployment: four CI jobs on every pull request; a merge to main deploys to Render."),
  diagram("scaling", 16.5, "Scaling"), caption("Figure A4. Scaling: today one service and SQLite; dashed is the plan for many users."),
  diagram("monitoring", 15, "Monitoring"), caption("Figure A5. Monitoring: signals measured today and planned alerts."),
];

const doc = new Document({
  creator: "Team Dharatal", lastModifiedBy: "Team Dharatal",
  title: "Dharatal: Technical Documentation, NHAI Innovation Hackathon 8.0",
  styles: {
    default: { document: { run: { font: FONT, size: BODY } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "000000" },
        paragraph: { spacing: { before: 220, after: 100 }, keepNext: true, keepLines: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 22, bold: true, color: "000000" },
        paragraph: { spacing: { before: 140, after: 70 }, keepNext: true, keepLines: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 21, bold: true, italics: true, color: "000000" },
        paragraph: { spacing: { before: 100, after: 50 }, keepNext: true, keepLines: true, outlineLevel: 2 } },
    ],
  },
  numbering: {
    config: [
      { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] },
      { reference: "steps", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360, hanging: 300 } } } }] },
    ],
  },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
      new TextRun({ text: "Dharatal technical documentation    Page ", size: 16, color: GREY }),
      new TextRun({ children: [PageNumber.CURRENT], size: 16, color: GREY }),
      new TextRun({ text: " of ", size: 16, color: GREY }),
      new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 16, color: GREY }),
    ] })] }) },
    children: [...titleBlock, ...body, ...appendix],
  }],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log("wrote", OUT); });
