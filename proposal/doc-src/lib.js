// Shared helpers for the proposal documents (same look as build.js).
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun,
  AlignmentType, WidthType, BorderStyle, LevelFormat, Footer, PageNumber, HeadingLevel,
  TableLayoutType, VerticalAlign, ExternalHyperlink,
} = require("docx");
const WORK = __dirname;
const ROOT = path.join(WORK, "..", "..");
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


module.exports = { fs, path, Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, AlignmentType, WidthType,
  BorderStyle, LevelFormat, Footer, PageNumber, HeadingLevel, TableLayoutType, ExternalHyperlink,
  FONT, BODY, SMALL, GREY, CONTENT_W, RULE_COLOUR, borders, runs, linked, P, H1, H2, B, N, caption, tableCaption, spacer, table,
  image, diagram, shot, ROOT, DIAGRAMS };
