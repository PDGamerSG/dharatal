"""Observation letter as a Word document, with a blank column for the consultant's reply."""

from __future__ import annotations

from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from ..chainage import format_chainage
from ..models import REVIEW_NOTE, SEVERITIES
from .register import evidence_line
from .dates import review_day
from ..checks.base import indian

SEVERITY_NOTE = {
    "critical": "Critical: affects approval of the DPR",
    "major": "Major: to be corrected before approval",
    "minor": "Minor: to be corrected in the final DPR",
    "advisory": "Advisory: for the consultant to confirm",
}


def _indic(paragraph, text: str, bold: bool = False):
    """A run in an Indian script, with a font that has the glyphs for it."""
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "Nirmala UI"
    fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
    for attr in ("w:cs", "w:eastAsia", "w:hAnsi"):
        fonts.set(qn(attr), "Nirmala UI")
    return run


def write_letter(
    result: dict[str, Any],
    path: str,
    include_rejected: bool = False,
    translations: dict[str, dict[str, Any]] | None = None,
    language: str | None = None,
    formal: dict[str, Any] | None = None,
) -> None:
    """Write the letter. With ``translations`` (observation id to translated fields) the letter is bilingual."""
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Mm(297), Mm(210)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Mm(15))
    style = doc.styles["Normal"]
    style.font.size = Pt(9)

    project = result["project"]
    if formal:
        # The letter as issued: number, date, addressee and subject before the observations.
        top = doc.add_paragraph()
        top.add_run(f"Letter No. {formal['number']}").bold = True
        top.add_run(f"\t\tDated {formal['date']}")
        doc.add_paragraph("To\n" + (formal.get("addressee") or "The DPR Consultant"))
        subject = doc.add_paragraph()
        subject.add_run("Subject: ").bold = True
        subject.add_run(f"Observations on the Detailed Project Report of {project.get('name') or 'the project'}, "
                        f"submission R{formal['revision']}.")
        doc.add_paragraph("Sir/Madam,\nThe submission has been reviewed. The observations below are to be complied with, or "
                          "answered with reasons, in the next submission. Each observation cites the document, page and value it "
                          "relies upon.")
    doc.add_heading("Observations on the Detailed Project Report", level=1)
    doc.add_paragraph(f"Project: {project.get('name', '')}")
    doc.add_paragraph(f"National Highway: {('NH-' + project['nh_number']) if project.get('nh_number') else '-'}        Review of: {review_day(result['generated_at'])}")
    note = doc.add_paragraph()
    run = note.add_run(
        f"{REVIEW_NOTE} The observations below were prepared with software assistance. "
        "Each one cites the document, page and value it relies upon. "
        "Observations decided by the reviewing officer are marked."
    )
    run.italic = True
    if translations:
        bi = doc.add_paragraph()
        bi.add_run(
            f"Bilingual copy: each observation is followed by its {language or 'translated'} text. The translation is by machine "
            "and was accepted only where it keeps every number of the English text. The English text governs."
        ).italic = True

    observations = [o for o in result["observations"] if include_rejected or o.get("status") != "rejected"]
    cov = result["coverage"]
    doc.add_paragraph(
        f"Scope of this review: {cov['files']} files, {cov['pdf_pages_read']} of {cov['pdf_pages']} PDF pages and "
        f"{cov['sheets']} worksheets were read. {cov['checks_run']} checks examined {indian(cov['items_examined'])} items. "
        f"{len(observations)} observation{' is' if len(observations) == 1 else 's are'} listed."
    )

    n = 0
    for severity in SEVERITIES:
        group = [o for o in observations if o["severity"] == severity]
        if not group:
            continue
        doc.add_heading(SEVERITY_NOTE[severity], level=2)
        table = doc.add_table(rows=1, cols=6)
        table.style = "Table Grid"
        widths = [Mm(10), Mm(72), Mm(70), Mm(48), Mm(42), Mm(25)]
        for cell, text, width in zip(
            table.rows[0].cells,
            ["No", "Observation", "Evidence", "Requirement relied upon", "Compliance action", "Consultant's reply"],
            widths,
        ):
            cell.width = width
            cell.paragraphs[0].add_run(text).bold = True
        for o in group:
            n += 1
            row = table.add_row().cells
            for cell, width in zip(row, widths):
                cell.width = width
            row[0].text = str(n)
            p = row[1].paragraphs[0]
            head = o.get("wording") or o["title"]
            p.add_run(head).bold = True
            if o["detail"].strip() != head.strip():
                row[1].add_paragraph(o["detail"])
            t = (translations or {}).get(o["id"])
            if t:
                fields = t["fields"]
                _indic(row[1].add_paragraph(), fields["title"], bold=True)
                if fields.get("detail") and fields["detail"] != fields["title"]:
                    _indic(row[1].add_paragraph(), fields["detail"])
            meta = f"Ref {o['id']} | {o['check_id']}"
            if o.get("chainage") is not None:
                meta += f" | Ch. {format_chainage(round(o['chainage']))}"
            status = o.get("status", "pending_review")
            meta += " | " + ("Machine-generated, pending officer review" if status == "pending_review" else f"Officer: {status}")
            row[1].add_paragraph(meta).runs[0].italic = True
            row[2].text = "\n".join(evidence_line(e) for e in o["evidence"])
            req = o["requirement"]
            row[3].text = f"{req['ref']}\n{req['text']}" + (
                "\n(Clause value to be verified against the code.)" if req.get("status") == "to_verify" else ""
            )
            row[4].text = o["action"]
            if t and t["fields"].get("action"):
                _indic(row[4].add_paragraph(), t["fields"]["action"])
            row[5].text = ""
    if result.get("ground", {}).get("attribution") and any(o["category"] == "ground" for o in observations):
        doc.add_paragraph("")
        doc.add_paragraph(f"Ground observations use open map data and must be verified on site. {result['ground']['attribution']}")
    if formal:
        doc.add_paragraph("")
        sign = doc.add_paragraph("Yours faithfully,\n\n\n" + (formal.get("officer") or "") + "\n" + formal.get("signatory", "Project Director"))
        sign.alignment = 2  # right
        if formal.get("log_head"):
            foot = doc.add_paragraph()
            foot.add_run(f"The officer's decisions behind this letter are recorded in a hash-chained log; its head at issue was "
                         f"{formal['log_head'][:16]}. The issue of this letter is entered in the same log with the SHA-256 of "
                         "this file.").italic = True
    doc.save(path)
