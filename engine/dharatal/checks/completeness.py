"""Completeness of the submission and of the tables inside it."""

from __future__ import annotations

import re
from collections import defaultdict

from ..extract.lexicon import load_pack
from ..models import Evidence, Requirement
from .base import ReviewContext, ev, plural

_DASH = re.compile(r"^\s*(-+|–|—|nil|n/?a)\s*$", re.I)
_UNDECIDED = re.compile(r"\btbd\b|to\s+be\s+(decided|finali[sz]ed|updated|confirmed)", re.I)
SCHEDULE_KINDS = {"schedule_a", "schedule_b", "schedule_c", "schedule_d"}


def _requirement(pack: dict, text: str) -> Requirement:
    return Requirement(
        ref=pack["basis"]["ref"], text=text, basis="completeness", status=pack["basis"]["status"]
    )


def required_documents(ctx: ReviewContext) -> None:
    pack = ctx.completeness or load_pack("completeness_nh_dpr.yaml")
    run = ctx.start("CP-01", "All required volumes are in the submission", "completeness")
    kinds = {d.kind for d in ctx.docs}
    matrix = []
    for item in pack["required_documents"]:
        run.examined += 1
        found_as = None
        if item["kind"] in kinds:
            found_as = "document"
        elif item.get("chapter"):
            pattern = re.compile(r"^\s*(?:chapter\s*)?[\d.]*\s*[^\n]{0,40}(" + item["chapter"] + ")", re.I | re.M)
            for doc in ctx.docs:
                if doc.format != "pdf":
                    continue
                for page in doc.pages:
                    if pattern.search(page.text):
                        found_as = f"chapter in {doc.name}, p.{page.number}"
                        break
                if found_as:
                    break
        matrix.append({"kind": item["kind"], "label": item["label"], "severity": item["severity"], "found": found_as})
        if found_as:
            continue
        ctx.flag(
            run,
            key=["missing-doc", item["kind"]],
            severity=item["severity"],
            title=f"{item['label']} is not in the submission",
            detail=(
                f"No file of the submission was recognised as '{item['label']}'"
                + (", and no chapter with this subject was found in the reports." if item.get("chapter") else ".")
                + f" Files received: {len(ctx.docs)}."
            ),
            evidence=[
                Evidence(label="Files in the submission", value=f"{len(ctx.docs)} files", snippet="; ".join(d.name for d in ctx.docs)[:400])
            ],
            requirement=_requirement(pack, f"The DPR submission must include: {item['label']}."),
            action="Submit the missing volume, or point to the file that contains it.",
            subject=item["label"],
            confidence=0.9,
        )
    ctx.particulars["completeness_matrix"] = matrix


def main_report_sections(ctx: ReviewContext) -> None:
    pack = ctx.completeness or load_pack("completeness_nh_dpr.yaml")
    run = ctx.start("CP-02", "The Main Report has the expected chapters", "completeness")
    reports = [d for d in ctx.docs if d.kind == "main_report" and d.format == "pdf"]
    if not reports:
        run.skipped_reason = "No Main Report in the submission."
        return
    headings = "\n".join(
        line
        for d in reports
        for p in d.pages
        for line in p.text.splitlines()
        if re.match(r"^\s*(chapter\s*\d+|\d+(\.\d+)?\.?\s+[A-Z])", line, re.I) and len(line) < 120
    )
    for item in pack["main_report_sections"]:
        run.examined += 1
        if re.search(item["pattern"], headings, re.I):
            continue
        ctx.flag(
            run,
            key=["missing-section", item["label"]],
            severity="minor",
            title=f"Main Report has no chapter heading for '{item['label']}'",
            detail="No numbered heading of the Main Report matches this subject. The content may be missing or under another title.",
            evidence=[
                Evidence(
                    label="Main Report searched",
                    value=f"{sum(len(d.pages) for d in reports)} pages",
                    doc_id=reports[0].id,
                    doc_name=reports[0].name,
                    doc_kind="main_report",
                    snippet=headings[:400],
                )
            ],
            requirement=_requirement(pack, f"The Main Report is expected to cover: {item['label']}."),
            action="Add the chapter, or state where the subject is covered.",
            subject=item["label"],
            confidence=0.7,
        )


def blank_cells(ctx: ReviewContext) -> None:
    run = ctx.start("CP-03", "Schedule tables have no blank or 'to be decided' cells", "completeness")
    per_table: dict[tuple[str, int], list] = defaultdict(list)
    docs = {d.id: d for d in ctx.docs}
    usual: dict[tuple[str, int, str], bool] = {}

    def usually_filled(r, column: str) -> bool:
        """Whether this column has a value in most rows, so that a blank is an omission.

        A column that is empty in most rows is one that does not apply to them, or one whose value
        is printed once for a group of rows.
        """
        key = (r.doc_id, r.table or 0, column)
        if key not in usual:
            table = docs[r.doc_id].tables[r.table] if r.table is not None and r.table < len(docs[r.doc_id].tables) else None
            col = table.header.index(column) if table is not None and column in table.header else None
            if col is None:
                usual[key] = True
            else:
                cells = [row[col] if col < len(row) else "" for row in table.rows]
                filled = sum(1 for c in cells if c and not _DASH.match(c))
                usual[key] = len(cells) >= 1 and filled >= 0.8 * len(cells)
        return usual[key]

    for r in ctx.records:
        if r.doc_kind not in SCHEDULE_KINDS or r.is_total or r.kind == "param":
            continue
        run.examined += 1
        blank = [c for c in (r.get("_blank") or []) if usually_filled(r, c) or _UNDECIDED.search(r.src().snippet or "")]
        if blank:
            r.attrs["_blank"] = blank
            per_table[(r.doc_id, r.ltable if r.ltable is not None else r.table or 0)].append(r)
    for (doc_id, _), rows in per_table.items():
        columns = sorted({c for r in rows for c in r.get("_blank")})
        ctx.flag(
            run,
            key=["blank", doc_id, rows[0].ltable, len(rows)],
            severity="minor",
            title=f"{plural(len(rows), 'row')} with blank or undecided cells in '{rows[0].src().caption or 'table'}' of {rows[0].doc_name}",
            detail=f"Columns left blank, '-' or 'to be decided': {', '.join(columns)}. A technical schedule becomes part of the contract and must be complete.",
            evidence=[ev(f"Row {r.row}", r) for r in rows[:5]],
            requirement=Requirement(
                ref="Completeness of technical schedules",
                text="Every row of a technical schedule must give all particulars.",
                basis="completeness",
            ),
            action="Fill in the missing particulars.",
            subject=rows[0].src().caption or "schedule table",
            chainage=rows[0].get("chainage") or rows[0].get("ch_from"),
        )


def placeholders(ctx: ReviewContext) -> None:
    pack = ctx.completeness or load_pack("completeness_nh_dpr.yaml")
    run = ctx.start("CP-04", "No placeholder or broken-reference text is left", "completeness")
    patterns = [re.compile(p, re.I) for p in pack["placeholders"]]
    for doc in ctx.docs:
        if doc.format != "pdf" or doc.kind in ("drawings", "tcs"):
            continue  # sign faces on a drawing carry sample legends such as "XXXXX"
        hits = []
        for page in doc.pages:
            run.examined += 1
            for pattern in patterns:
                for m in pattern.finditer(page.text):
                    start = page.text.rfind("\n", 0, m.start()) + 1
                    end = page.text.find("\n", m.end())
                    hits.append((page.number, m.group(0), page.text[start : end if end != -1 else None].strip()[:160]))
        if not hits:
            continue
        ctx.flag(
            run,
            key=["placeholder", doc.id, len(hits)],
            severity="minor",
            title=f"{plural(len(hits), 'placeholder or broken reference', 'placeholders or broken references')} left in {doc.name}",
            detail="Text such as 'Error! Reference source not found', 'XXXX' or 'to be updated' shows that the document was not finished. "
            f"Pages: {', '.join(str(p) for p in sorted({h[0] for h in hits})[:15])}.",
            evidence=[
                Evidence(label="Placeholder text", value=text, doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind, page=page, snippet=line)
                for page, text, line in hits[:5]
            ],
            requirement=Requirement(
                ref="Completeness of the DPR",
                text="A submitted document must not contain placeholder text or broken cross-references.",
                basis="completeness",
            ),
            action="Complete the text and repair the cross-references.",
            subject=doc.name,
        )


def unread_pages(ctx: ReviewContext) -> None:
    run = ctx.start("CP-05", "Pages that could not be read by machine are declared", "completeness")
    for doc in ctx.docs:
        if doc.format != "pdf":
            continue
        run.examined += len(doc.pages)
        unread = [p.number for p in doc.pages if not p.machine_readable]
        if not unread:
            continue
        ctx.flag(
            run,
            key=["unread", doc.id, len(unread)],
            severity="advisory",
            title=f"{len(unread)} of {plural(len(doc.pages), 'page')} of {doc.name} {'has' if len(unread) == 1 else 'have'} no machine-readable text",
            detail=(
                "These pages are scanned images or drawings without a text layer. No check in this review examined them. "
                f"Pages: {', '.join(str(n) for n in unread[:25])}{' ...' if len(unread) > 25 else ''}."
            ),
            evidence=[
                Evidence(label="Page without text", value=f"p.{n}", doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind, page=n)
                for n in unread[:3]
            ],
            requirement=Requirement(
                ref="Coverage of this review",
                text="The review must state which parts of the submission were not examined, so that they are reviewed by hand.",
                basis="completeness",
            ),
            action="Review these pages by hand, or ask the consultant for a text-searchable copy.",
            subject=doc.name,
        )


ALL = [required_documents, main_report_sections, blank_cells, placeholders, unread_pages]
