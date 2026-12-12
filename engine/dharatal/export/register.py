"""Observation register as a workbook: summary, observations, checks run, documents, ground crossings."""

from __future__ import annotations

from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from ..chainage import format_chainage
from .dates import review_day

CATEGORY = {"arithmetic": "Arithmetic", "cross_document": "Across documents", "code": "Codes",
            "completeness": "Completeness", "ground": "Ground"}
from ..models import REVIEW_NOTE

FILL = {
    "critical": PatternFill("solid", fgColor="F4C7C3"),
    "major": PatternFill("solid", fgColor="FCE0B5"),
    "minor": PatternFill("solid", fgColor="FFF4C2"),
    "advisory": PatternFill("solid", fgColor="D9E7F5"),
}
HEAD = PatternFill("solid", fgColor="1F2A37")
WRAP = Alignment(wrap_text=True, vertical="top")


def evidence_line(e: dict[str, Any]) -> str:
    if e.get("kind") == "ground":
        return f"{e['label']}: {e['value']}" + (f" [{e['url']}]" if e.get("url") else "")
    where = [e.get("doc_name") or ""]
    if e.get("page"):
        where.append(f"p.{e['page']}")
    if e.get("sheet"):
        where.append(f"sheet '{e['sheet']}'")
    if e.get("cell"):
        where.append(f"cell {e['cell']}")
    if e.get("caption"):
        where.append(str(e["caption"]))
    if e.get("row"):
        where.append(f"row {e['row']}")
    return f"{e['label']}: {e['value']}  ({', '.join(w for w in where if w)})"


def _header(ws, titles: list[str], widths: list[int]) -> None:
    ws.append(titles)
    for i, w in enumerate(widths, start=1):
        cell = ws.cell(row=ws.max_row, column=i)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEAD
        cell.alignment = WRAP
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=ws.max_row + 1, column=1)


def write_register(result: dict[str, Any], path: str, log: dict[str, Any] | None = None) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    project = result["project"]
    cov = result["coverage"]
    rows = [
        ("DPR review: observation register", ""),
        (REVIEW_NOTE, ""),
        ("", ""),
        ("Project", project.get("name", "")),
        ("National Highway", f"NH-{project['nh_number']}" if project.get("nh_number") else "-"),
        ("Review generated", review_day(result["generated_at"])),
        ("Engine", f"{result['engine']['name']} {result['engine']['version']}"),
        ("", ""),
        ("Files read", cov["files"]),
        ("PDF pages read / total", f"{cov['pdf_pages_read']} / {cov['pdf_pages']}"),
        ("Worksheets read", cov["sheets"]),
        ("Tables understood / found", f"{cov['tables_understood']} / {cov['tables']}"),
        ("Records extracted", cov["records"]),
        ("Checks run / skipped", f"{cov['checks_run']} / {cov['checks_skipped']}"),
        ("Items examined by the checks", cov["items_examined"]),
        ("", ""),
        ("Observations", result["summary"]["total"]),
    ]
    for sev, n in result["summary"]["by_severity"].items():
        rows.append((f"  {sev.capitalize()}", n))
    if log is not None:
        rows += [
            ("", ""),
            ("Officer decisions logged", log["entries"]),
            ("Decision log chain", "intact" if log["ok"] else f"BROKEN at entry {log['broken_at']}"),
            ("Decision log head (SHA-256)", log["head"] or "-"),
        ]
    for r in rows:
        ws.append(r)
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"].font = Font(italic=True)
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 80

    ws = wb.create_sheet("Observations")
    _header(
        ws,
        ["No", "Id", "Severity", "Category", "Check", "Chainage", "Observation", "Detail", "Evidence",
         "Requirement relied upon", "Requirement text", "Clause status", "Suggested compliance action",
         "Confidence", "Officer decision", "Officer remarks", "Consultant's reply", "Consultant's position"],
        [5, 14, 10, 15, 9, 11, 48, 60, 70, 34, 50, 14, 50, 11, 16, 30, 40, 18],
    )
    for n, o in enumerate(result["observations"], start=1):
        ws.append(
            [
                n,
                o["id"],
                o["severity"].capitalize(),
                CATEGORY.get(o["category"], o["category"]),
                o["check_id"],
                format_chainage(round(o["chainage"])) if o.get("chainage") is not None else "",
                o["title"],
                o["detail"],
                "\n".join(evidence_line(e) for e in o["evidence"]),
                o["requirement"]["ref"],
                o["requirement"]["text"],
                o["requirement"]["status"].replace("_", " "),
                o["action"],
                o["confidence"],
                o.get("status", "pending_review").replace("_", " "),
                o.get("remark", ""),
                "",
                "",
            ]
        )
        row = ws.max_row
        for cell in ws[row]:
            cell.alignment = WRAP
        ws.cell(row=row, column=3).fill = FILL[o["severity"]]
    if result["observations"]:
        dv = DataValidation(type="list", formula1='"pending review,accepted,rejected,referred"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"O2:O{ws.max_row}")
        positions = DataValidation(type="list", formula1='"Complied,Partly complied,Not agreed,Clarified"', allow_blank=True)
        ws.add_data_validation(positions)
        positions.add(f"R2:R{ws.max_row}")
    ws.auto_filter.ref = f"A1:R{ws.max_row}"

    ws = wb.create_sheet("Checks run")
    _header(ws, ["Check", "What it verifies", "Category", "Items examined", "Observations", "Not run because"], [10, 70, 16, 15, 14, 60])
    for c in result["checks"]:
        ws.append([c["check_id"], c["title"], CATEGORY.get(c["category"], c["category"]), c["examined"], c["flagged"], c["skipped_reason"] or ""])

    ws = wb.create_sheet("Documents")
    _header(ws, ["File", "Recognised as", "Pages / sheets", "Tables", "Records", "Pages not machine-readable", "SHA-256"], [50, 44, 14, 9, 10, 30, 68])
    for d in result["documents"]:
        ws.append(
            [d["name"], d["kind_label"], d["pages"], d["tables"], d["records"],
             ", ".join(str(p) for p in d["unread_pages"][:40]), d["sha256"]]
        )

    if result.get("crossings"):
        ws = wb.create_sheet("Ground crossings")
        _header(ws, ["Chainage", "Feature", "Type", "Name", "Latitude", "Longitude", "In the DPR as", "Status", "Map link"], [12, 12, 12, 30, 12, 12, 44, 14, 46])
        for c in result["crossings"]:
            ws.append(
                [format_chainage(round(c["chainage"])), c["kind"], c["subtype"], c.get("name") or c.get("ref") or "",
                 c["lat"], c["lon"], c.get("matched") or "", c.get("status", "").replace("_", " "), c.get("url", "")]
            )
        ws.append([])
        ws.append([result["ground"].get("attribution", "")])
    wb.save(path)
