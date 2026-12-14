"""Writes the documents of the synthetic DPR (PDF schedules and report, XLSX workbooks, KML)."""

from __future__ import annotations

import os
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..chainage import format_chainage as km
from ..geo.alignment import write_kml
from .design import (
    FOREST_END, FOREST_START, RESERVE_OFFSET, RESERVE_START, TYPE_NAMES, VEHICLE_CLASSES, boq_total, hydrology, pcu,
    span_text,
)

NOTICE = "Synthetic document for software testing. Not a real project."
_styles = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_styles["BodyText"], fontSize=9.5, leading=13)
CELL = ParagraphStyle("cell", parent=_styles["BodyText"], fontSize=8, leading=10)
H1 = ParagraphStyle("h1", parent=_styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=_styles["Heading3"], fontSize=10.5, spaceBefore=8, spaceAfter=3)
TITLE = ParagraphStyle("title", parent=_styles["Title"], fontSize=15)
CAPTION = ParagraphStyle("caption", parent=_styles["BodyText"], fontSize=9, leading=12, spaceBefore=6, spaceAfter=2)


class Pdf:
    def __init__(self, path: str, running_title: str) -> None:
        self.path = path
        self.running_title = running_title
        self.flow: list[Any] = []

    def title(self, *lines: str) -> None:
        for line in lines:
            self.flow.append(Paragraph(line, TITLE))
        self.flow.append(Spacer(1, 6))

    def h(self, text: str, level: int = 1) -> None:
        self.flow.append(Paragraph(text, H1 if level == 1 else H2))

    def p(self, text: str) -> None:
        self.flow.append(Paragraph(text, BODY))
        self.flow.append(Spacer(1, 3))

    def table(self, caption: str, header: list[str], rows: list[list[Any]], widths: list[float] | None = None,
              pad: float | None = None, font: float | None = None) -> None:
        self.flow.append(Paragraph(caption, CAPTION))
        cell = CELL if font is None else ParagraphStyle(f"cell{font}", parent=CELL, fontSize=font, leading=font + 2)
        data = [[Paragraph(f"<b>{h}</b>", cell) for h in header]]
        for row in rows:
            data.append([Paragraph(str(c), cell) for c in row])
        t = Table(data, repeatRows=1, colWidths=[w * mm for w in widths] if widths else None)
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.9, 0.9, 0.9)),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
                + ([("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad)] if pad is not None else [])
            )
        )
        self.flow.append(t)
        self.flow.append(Spacer(1, 6))

    def build(self) -> None:
        def decorate(canvas, doc) -> None:
            canvas.saveState()
            canvas.setFont("Helvetica", 7.5)
            canvas.drawString(18 * mm, A4[1] - 11 * mm, self.running_title)
            canvas.drawRightString(A4[0] - 18 * mm, A4[1] - 11 * mm, NOTICE)
            canvas.drawCentredString(A4[0] / 2, 9 * mm, f"Page {doc.page}")
            canvas.restoreState()

        SimpleDocTemplate(
            self.path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm,
            title=self.running_title,
        ).build(self.flow, onFirstPage=decorate, onLaterPages=decorate)


def _f(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}"


def _length_km(v: dict[str, Any]) -> str:
    return f"{v.get('length_km_text', v['length_m'] / 1000):.3f}"


def _structure_rows(v: dict[str, Any], types: tuple[str, ...], clearance: bool = False) -> list[list[Any]]:
    rows = []
    blanks = v.get("blank_spans", set())
    for i, s in enumerate([s for s in v["structures"] if s["type"] in types], start=1):
        span = "-" if s["ch"] in blanks else span_text(s)
        total = "-" if s["ch"] in blanks else _f(s.get("length_print", s["length"]), 2)
        row = [i, km(s["ch"]), TYPE_NAMES[s["type"]], span, total, _f(s["width"])]
        if clearance:
            row += [_f(s.get("vc", 0.0)), _f(s.get("lc", 0.0))]
        rows.append(row)
    return rows


STRUCT_HEADER = ["Sl No", "Design Chainage (km)", "Type of Structure", "Span Arrangement (m)", "Total Length (m)", "Width (m)"]
CLEAR_HEADER = STRUCT_HEADER + ["Vertical Clearance (m)", "Lateral Clearance (m)"]
STRUCT_W = [12, 28, 52, 32, 26, 20]
CLEAR_W = [10, 24, 44, 26, 22, 16, 18, 18]
BRIDGES = ("major_bridge", "minor_bridge")
CULVERTS = ("box_culvert", "pipe_culvert")
UNDERPASSES = ("vup", "lvup", "svup")


def _tcs_rows(v: dict[str, Any]) -> tuple[list[list[Any]], float]:
    rows = []
    total = 0.0
    for i, t in enumerate(v["tcs"], start=1):
        length = t.get("length_print", t["to"] - t["from"])
        total += length
        rows.append([i, km(t["from"]), km(t["to"]), _f(length, 0), t["type"], t["formation"]])
    return rows, total


def _counts(v: dict[str, Any]) -> dict[str, int]:
    out = {t: sum(1 for s in v["structures"] if s["type"] == t) for t in TYPE_NAMES}
    out.update(v.get("count_override", {}))
    return out


def write_schedule_a(v: dict[str, Any], path: str) -> None:
    pdf = Pdf(path, "Schedule A: Site of the Project")
    pdf.title("SCHEDULE - A", "(See Clause 2.1 and 8.1)", "Site of the Project")
    pdf.h("1 The Site")
    pdf.p(
        f"The Site of the Project Highway comprises the existing road on NH-{v['nh']}. "
        f"The total length of the Project Highway is {_length_km(v)} km. "
        "The land, carriageway and structures comprising the Site are described below."
    )
    pdf.h("2 Existing Carriageway")
    pdf.p("The existing road is a two-lane carriageway with earthen shoulders. The terrain is plain and rolling terrain.")
    pdf.h("3 Existing Structures")
    rows = [
        [i, km(e["ech"]), km(e["ch"]), TYPE_NAMES.get(e["type"], "Slab Culvert"), f"{e['n']} x {e['span']:.1f}", _f(e["width"]), e["condition"]]
        for i, e in enumerate(v["existing"], start=1)
    ]
    pdf.table(
        "Table 3.1: Existing bridges and culverts on the Site",
        ["Sl No", "Existing Chainage (km)", "Design Chainage (km)", "Type of Structure", "Span Arrangement (m)", "Width (m)", "Condition"],
        rows,
        [12, 28, 28, 40, 30, 18, 18],
    )
    pdf.h("4 Right of Way and Land Acquisition")
    headers = ["Design Chainage From (km)", "Design Chainage To (km)", "Village", "District"]
    pdf.table(
        "Table 4.1: Right of way by stretch",
        headers + ["Existing ROW (m)", "Proposed ROW (m)"],
        [[km(r["from"]), km(r["to"]), r["village"], r["district"], r["existing"], r["proposed"]]
         for r in v["right_of_way"]],
        [31, 31, 26, 26, 27, 27],
    )
    areas = [[km(r["from"]), km(r["to"]), r["village"], r["district"], r["additional"], _f(r["area"], 4)]
             for r in v["land"]]
    areas.append(["Total", "", "", "", "", _f(sum(r["area"] for r in v["land"]), 4)])
    pdf.table(
        "Table 4.2: Land acquisition statement",
        headers + ["Additional land width (m)", "Land area (ha)"],
        areas, [31, 31, 26, 26, 27, 27],
    )
    pdf.build()


def write_schedule_b(v: dict[str, Any], path: str) -> None:
    pdf = Pdf(path, "Schedule B: Development of the Project Highway")
    pdf.title("SCHEDULE - B", "(See Clause 2.1)", "Development of the Project Highway")
    pdf.h("1 Development of the Project Highway")
    pdf.p(
        f"Development of the Project Highway shall include four-laning of NH-{v['nh']}. "
        f"The total length of the Project Highway is {_length_km(v)} km, "
        f"from design chainage {km(0)} to design chainage {km(v['length_m'])}."
    )
    pdf.h("2 Width of Carriageway")
    pdf.p(f"The carriageway width shall be {_f(v['carriageway_m'])} m for each direction of travel, with paved shoulders of {_f(v.get('paved_shoulder_m', 2.5))} m.")
    pdf.h("3 Typical Cross Sections")
    rows, total = _tcs_rows(v)
    rows.append(["Total", "", "", _f(v.get("tcs_total_print", total), 0), "", ""])
    pdf.table(
        "Table 3.1: Typical cross-section schedule",
        ["Sl No", "Design Chainage From (km)", "Design Chainage To (km)", "Length (m)", "TCS Type", "Total formation width (m)"],
        rows,
        [14, 34, 34, 24, 24, 34],
    )
    pdf.h("4 Junctions")
    pdf.table(
        "Table 4.1: Junctions to be developed",
        ["Sl No", "Design Chainage (km)", "Type of Junction", "Cross Road"],
        [[i, km(j["ch"]), j["type"], j["road"]] for i, j in enumerate(v["junctions"], start=1)],
        [16, 36, 60, 56],
    )
    pdf.h("5 Structures")
    pdf.h("5.1 Major Bridges", 2)
    pdf.table("Table 5.1: Major bridges to be constructed", STRUCT_HEADER, _structure_rows(v, ("major_bridge",)), STRUCT_W)
    pdf.h("5.2 Minor Bridges", 2)
    pdf.table("Table 5.2: Minor bridges to be constructed", STRUCT_HEADER, _structure_rows(v, ("minor_bridge",)), STRUCT_W)
    pdf.h("5.3 Culverts", 2)
    pdf.table("Table 5.3: Culverts to be constructed", STRUCT_HEADER, _structure_rows(v, CULVERTS), STRUCT_W)
    pdf.h("5.4 Underpasses", 2)
    pdf.table("Table 5.4: Underpasses to be constructed", CLEAR_HEADER, _structure_rows(v, UNDERPASSES, True), CLEAR_W)
    pdf.h("5.5 Summary of Structures", 2)
    counts = _counts(v)
    rows = [[TYPE_NAMES[t], counts[t]] for t in TYPE_NAMES]
    rows.append(["Total", sum(counts.values())])
    pdf.table("Table 5.5: Summary of structures to be constructed", ["Type of Structure", "Nos."], rows, [90, 30])
    pdf.h("6 Pavement")
    pdf.p(f"The flexible pavement shall be designed for a design traffic of {v['msa']} msa.")
    pdf.table(
        "Table 6.1: Pavement composition of the main carriageway",
        ["Layer", "Thickness (mm)"],
        [[x["layer"], x["mm"]] for x in v["layers"]],
        [90, 40],
    )
    pdf.h("7 Median Openings")
    pdf.table(
        "Table 7.1: Median openings",
        ["Sl No", "Design Chainage (km)", "Length (m)", "Setting"],
        [[i, km(o["ch"]), o["length"], o["setting"]] for i, o in enumerate(v.get("medians", []), start=1)],
        [16, 40, 30, 60],
    )
    pdf.build()


def write_schedule_c(v: dict[str, Any], path: str) -> None:
    pdf = Pdf(path, "Schedule C: Project Facilities")
    pdf.title("SCHEDULE - C", "(See Clause 2.1)", "Project Facilities")
    pdf.h("1 Project Facilities")
    pdf.p("The Project Facilities shall be constructed in conformity with Annex-I of this Schedule." + v.get("extra_text_c", ""))
    pdf.h("2 Description of Project Facilities")
    pdf.table(
        "Table 2.1: Toll plaza and wayside facilities",
        ["Sl No", "Facility", "Design Chainage (km)", "Side"],
        [[i, f["type"], km(f["ch"]), f["side"]] for i, f in enumerate(v["facilities"], start=1)],
        [16, 70, 40, 30],
    )
    pdf.build()


def write_schedule_d(v: dict[str, Any], path: str) -> None:
    bc = v.get("bc_mm_text", v["layers"][0]["mm"])
    pdf = Pdf(path, "Schedule D: Specifications and Standards")
    pdf.title("SCHEDULE - D", "(See Clause 2.1)", "Specifications and Standards")
    pdf.h("1 Construction")
    pdf.p("The Project Highway shall conform to the Manual of Specifications and Standards for Four Laning of Highways (IRC:SP:84-2019).")
    pdf.h("2 Design Standards")
    pdf.p(
        f"The design speed shall be {v['design_speed']} km/h throughout the Project Highway. "
        "No deviation from the Manual is proposed."
    )
    pdf.h("3 Pavement")
    pdf.p(
        f"The wearing course shall be Bituminous Concrete (BC) of {bc} mm. "
        f"The binder course shall be Dense Bituminous Macadam (DBM) of {v['layers'][1]['mm']} mm."
    )
    pdf.build()


def write_main_report(v: dict[str, Any], path: str) -> None:
    counts = _counts(v)
    counts.update(v.get("prose_count_override", {}))
    civil_cr = boq_total(v["boq"]) / 1e7
    omit = v.get("omit_chapters", set())
    pdf = Pdf(path, "Detailed Project Report: Main Report")
    pdf.title("Detailed Project Report", "Volume I: Main Report")
    pdf.h("1 Executive Summary")
    pdf.p(
        f"This report covers four-laning of NH-{v['nh']}. The total length of the project highway is {_length_km(v)} km. "
        f"The design speed adopted is {v['design_speed']} km/h. The proposed Right of Way is {v['row_m']} m."
    )
    pdf.p(
        f"The project includes {counts['major_bridge']} major bridges, {counts['minor_bridge']} minor bridges, "
        f"{counts['box_culvert']} box culverts and {counts['pipe_culvert']} pipe culverts. "
        f"It also includes {counts['vup']} VUPs, {counts['lvup']} LVUPs and {counts['svup']} SVUPs. "
        "One toll plaza is proposed."
    )
    pdf.p(f"The civil construction cost of the project is Rs. {civil_cr:,.2f} crore.")
    if v.get("placeholder"):
        pdf.p("Details of the homogeneous sections are given in Error! Reference source not found. of this report.")
    pdf.h("2 Project Description")
    pdf.p("The project highway passes through plain and rolling terrain. The existing road is a two-lane carriageway.")
    pdf.h("3 Traffic Surveys and Analysis")
    t = v["traffic"]
    pdf.p(f"Classified traffic volume counts were carried out for {t['count_days']} days at three locations. "
          f"The design traffic is {v['msa']} msa for the design period.")
    pdf.p(
        f"Commercial traffic in the year of opening is {t['cvpd']:,} commercial vehicles per day in both directions, "
        f"growing at {t['growth']:.1f}% a year. The vehicle damage factor adopted is {t['vdf']} and the lane distribution "
        f"factor is {t['ldf']} for each direction."
    )
    rows = []
    for st in v["traffic_counts"]:
        daily = [st["counts"][key] for _, key, _, _ in VEHICLE_CLASSES]
        stated = st.get("pcu_print", pcu(st["counts"]))
        rows.append([st["name"], km(st["ch"]), *[f"{n:,}" for n in daily], f"{sum(daily):,}", f"{round(stated):,}"])
    pdf.table(
        "Table 3.1: Classified traffic volume count (average daily traffic, vehicles per day)",
        ["Count Station", "Location (km)", *[h for h, _, _, _ in VEHICLE_CLASSES], "Total Vehicles", "Total PCU"],
        rows, [12, 13] + [12.4] * len(VEHICLE_CLASSES) + [13, 12], pad=2, font=7,
    )
    pr = v["projection"]
    busiest = max(v["traffic_counts"], key=lambda st: pcu(st["counts"]))
    pdf.p(
        f"The busiest count station, {busiest['name']} at km {km(busiest['ch'])}, carries {pr['base_pcu']:,} PCU per day "
        f"in the base year {pr['base_year']}. With the growth rates adopted, this traffic is projected to reach "
        f"{pr['design_pcu']:,} PCU per day by {pr['design_year']}, the design year at the end of the concession period."
    )
    pdf.h("4 Engineering Surveys and Investigations")
    pdf.p("Topographic survey and material investigation were completed for the full length.")
    pdf.h("4.1 Geotechnical Investigation", 2)
    pdf.p("Sub-soil investigation by boreholes was completed at all bridge and underpass locations.")
    pdf.h("5 Design Standards")
    pdf.p(
        "The design basis is IRC:SP:84-2019. "
        f"The carriageway width is {_f(v['carriageway_m'])} m for each direction of travel."
    )
    pdf.h("6 Improvement Proposals")
    rows, total = _tcs_rows(v)
    rows.append(["Total", "", "", _f(total, 0), "", ""])
    pdf.table(
        "Table 6.1: Proposed typical cross-section schedule",
        ["Sl No", "Design Chainage From (km)", "Design Chainage To (km)", "Length (m)", "TCS Type", "Total formation width (m)"],
        rows,
        [14, 34, 34, 24, 24, 34],
    )
    pdf.h("6.1 Proposed Structures", 2)
    pdf.table("Table 6.2: Proposed bridges", STRUCT_HEADER, _structure_rows(v, BRIDGES), STRUCT_W)
    pdf.table("Table 6.3: Proposed culverts", STRUCT_HEADER, _structure_rows(v, CULVERTS), STRUCT_W)
    pdf.table("Table 6.4: Proposed underpasses", CLEAR_HEADER, _structure_rows(v, UNDERPASSES, True), CLEAR_W)
    pdf.table(
        "Table 6.5: Proposed junctions",
        ["Sl No", "Design Chainage (km)", "Type of Junction", "Cross Road"],
        [[i, km(j["ch"]), j["type"], j["road"]] for i, j in enumerate(v["junctions"], start=1)],
        [16, 36, 60, 56],
    )
    pdf.h("7 Pavement Design")
    pdf.p(
        f"The pavement is designed for a design life of {v.get('design_life_text', v['design_life'])} years. "
        f"The design CBR of the subgrade is {v['cbr']} %."
    )
    layer_text = ", ".join(f"{x['mm']} mm {x['layer']}" for x in v["layers"])
    pdf.p(f"The pavement composition is {layer_text}.")
    environment = "Environmental screening and a social impact assessment were carried out."
    if not v.get("omit_forest"):
        area = (FOREST_END - FOREST_START) * v["row_m"] / 10_000
        environment += (
            f" The alignment crosses the Synthetic reserve forest from {km(FOREST_START)} to {km(FOREST_END)}."
            f" Diversion of {area:.2f} ha of forest land requires Stage-I and Stage-II forest clearance."
        )
    if not v.get("omit_wildlife"):
        environment += (
            f" The Synthetic wildlife sanctuary is {RESERVE_OFFSET} m from the road at {km(RESERVE_START)}."
            " Check the notified eco-sensitive zone and seek wildlife clearance where applicable."
        )
    chapters = [
        ("8 Hydrology and Drainage Design", "Design discharge was computed for every cross-drainage structure."),
        ("9 Environmental Impact Assessment and Social Assessment", environment),
        ("10 Road Safety Audit", "A design-stage road safety audit was carried out and its recommendations are included."),
        ("11 Land Acquisition Plan", "Additional land is required at realignments and at the toll plaza."),
        ("12 Utility Relocation Plan", "Electric lines and water pipelines within the Right of Way will be relocated."),
        ("13 Typical Cross Sections", "Five typical cross sections are proposed. They are shown in the drawings volume."),
        ("14 Plan and Profile and General Arrangement Drawings", "Plan and profile drawings and GADs of all structures are in Volume III."),
        ("15 Cost Estimate", f"The civil construction cost of the project is Rs. {civil_cr:,.2f} crore, as detailed in the estimate."),
        ("16 Economic and Financial Analysis", "The project is economically viable."),
    ]
    for heading, text in chapters:
        if heading in omit:
            continue
        pdf.h(heading)
        pdf.p(text)
        if heading.startswith("8 "):
            _hydrology_table(pdf, v)
        elif heading.startswith("16 "):
            _economic_tables(pdf, v)
    pdf.build()


def _hydrology_table(pdf: Pdf, v: dict[str, Any]) -> None:
    rows = []
    soffits = v.get("soffit_override", {})
    for i, s in enumerate([s for s in v["structures"] if s["type"] in BRIDGES], start=1):
        q, hfl, soffit = hydrology(s)
        soffit = soffits.get(s["ch"], soffit)
        rows.append([i, km(s["ch"]), TYPE_NAMES[s["type"]], q, _f(hfl, 3), _f(soffit, 3)])
    pdf.table(
        "Table 8.1: Design discharge, HFL and soffit level of the bridges",
        ["Sl No", "Design Chainage (km)", "Type of Structure", "Design Discharge (cumecs)", "HFL (m)", "Soffit Level (m)"],
        rows,
        [12, 28, 40, 34, 26, 30],
    )


CASE_NAMES = {
    "base": "Base costs and base benefits",
    "cost": "Base costs plus 15% and base benefits",
    "benefit": "Base costs and base benefits minus 15%",
    "both": "Base costs plus 15% and base benefits minus 15%",
}


def _economic_tables(pdf: Pdf, v: dict[str, Any]) -> None:
    e = v["economics"]
    pdf.p(
        "The economic costs are the financial costs less taxes and duties. The benefits are savings in vehicle "
        f"operating cost and travel time over {len(e['years']) - 3} years of operation after three years of construction. "
        f"The EIRR of the project in the base case is {e['stated']['base']:.1f}%."
    )
    pdf.table(
        "Table 16.1: Economic cost and benefit stream (Rs crore)",
        ["Year", "Economic Cost (Rs crore)", "Economic Benefits (Rs crore)", "Net Benefit (Rs crore)"],
        [[y, _f(c, 2), _f(b, 2), _f(b - c, 2)] for y, c, b in zip(e["years"], e["cost"], e["benefit"])],
        [30, 42, 46, 42],
    )
    pdf.table(
        "Table 16.2: EIRR of the base case and the sensitivity cases",
        ["Sensitivity Case", "EIRR (%)"],
        [[CASE_NAMES[k], _f(value, 1)] for k, value in e["stated"].items() if k not in v.get("omit_cases", set())],
        [100, 30],
    )


def write_cost_estimate(v: dict[str, Any], path: str) -> None:
    wb = Workbook()
    bold = Font(bold=True)
    ws = wb.active
    ws.title = "Abstract"
    ws.append(["Abstract of Cost"])
    ws.append([])
    ws.append(["Sl No", "Description", "Amount (Rs.)"])
    grand = 0.0
    for i, sec in enumerate(v["boq"], start=1):
        amount = round(sum(x["amount"] for x in sec["items"]), 2)
        grand += amount
        shown: Any = "#REF!" if sec["code"] in v.get("error_sections", set()) else amount
        ws.append([i, sec["title"], shown])
    ws.append(["", "Total", round(grand, 2)])
    for cell in ws[3]:
        cell.font = bold

    ws = wb.create_sheet("BOQ")
    ws.append(["Bill of Quantities"])
    ws.append([])
    ws.append(["Item No", "Description of Item", "Unit", "Quantity", "Rate (Rs.)", "Amount (Rs.)"])
    grand = 0.0
    for sec in v["boq"]:
        ws.append([f"{sec['code']}. {sec['title']}"])
        sub = 0.0
        for x in sec["items"]:
            ws.append([x["no"], x["desc"], x["unit"], x["qty"], x["rate"], x["amount"]])
            sub += x["amount"]
        grand += sub
        ws.append(["", f"Sub-total {sec['code']}", "", "", "", round(sub + v.get("subtotal_delta", {}).get(sec["code"], 0.0), 2)])
    ws.append(["", "Grand Total", "", "", "", round(grand, 2)])

    ws = wb.create_sheet("Structures")
    ws.append(["Structure-wise Cost of Proposed Structures"])
    ws.append([])
    ws.append(["Sl No", "Design Chainage (km)", "Type of Structure", "Span Arrangement (m)", "Total Length (m)", "Amount (Rs.)"])
    rates = {"major_bridge": 68500.0 * 25, "minor_bridge": 61200.0 * 25, "box_culvert": 9650000.0, "pipe_culvert": 1485000.0,
             "vup": 84500000.0, "lvup": 41200000.0, "svup": 26800000.0}
    for i, s in enumerate(v["structures"], start=1):
        amount = rates[s["type"]] * (s["length"] if "bridge" in s["type"] else 1)
        ws.append([i, km(s["ch"]), TYPE_NAMES[s["type"]], span_text(s), s["length"], round(amount, 2)])
    wb.save(path)


def write_curve_report(v: dict[str, Any], path: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Horizontal Curves"
    ws.append(["Horizontal Alignment Report"])
    ws.append([])
    ws.append(["Curve No", "Chainage (km)", "Radius (m)", "Design Speed (km/h)", "Superelevation (%)"])
    for c in v["curves"]:
        ws.append([c["no"], km(c["ch"]), c["radius"], c["speed"], c["e"]])
    ws = wb.create_sheet("Vertical Profile")
    ws.append(["Vertical Alignment Report"])
    ws.append([])
    ws.append(["Sl No", "From (km)", "To (km)", "Length (m)", "Gradient (%)"])
    for i, g in enumerate(v["gradients"], start=1):
        ws.append([i, km(g["from"]), km(g["to"]), g["to"] - g["from"], g["grade"]])
    ws = wb.create_sheet("Vertical Curves")
    ws.append(["Vertical Curve Report"])
    ws.append([])
    ws.append(["VIP No", "Chainage (km)", "Grade In (%)", "Grade Out (%)", "Curve Length (m)", "Curve Type"])
    for c in v.get("vcurves", []):
        ws.append([c["no"], km(c["ch"]), c["g1"], c["g2"], c["length"], "Crest" if c["g1"] > c["g2"] else "Sag"])
    wb.save(path)


SHORT = {"major_bridge": "MJB", "minor_bridge": "MNB", "box_culvert": "B.C", "pipe_culvert": "P.C", "slab_culvert": "S.C",
         "vup": "VUP", "lvup": "LVUP", "svup": "SVUP"}
GAD_TYPES = ("major_bridge", "minor_bridge", "vup", "lvup", "svup")


def _drawing_span(s: dict[str, Any]) -> str:
    if s["type"] == "pipe_culvert":
        return f"{s['n']}X{s['span']:.1f} Ø M"
    return f"{s['n']}X{s['span']:.1f} M"


def write_drawings(v: dict[str, Any], path: str) -> None:
    """Volume III: plan and profile sheets with a structure detail line per structure, and a GAD per bridge and underpass.

    The sheets carry only text and a few lines, as a vector drawing exported to PDF does: the reader takes
    the structure particulars from the text, never from the picture.
    """
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen import canvas as rl_canvas

    w, h = landscape(A3)
    c = rl_canvas.Canvas(path, pagesize=(w, h))
    c.setTitle("Volume III: Drawings (Plan and Profile, GAD)")
    existing = {e["ch"]: e for e in v["existing"]}
    structures = sorted(v["structures"], key=lambda s: s["ch"])
    sheet_m = 2000.0
    start, end = 0.0, float(v["length_m"])  # the synthetic corridor starts at km 0+000

    def frame(title: str) -> None:
        c.setFont("Helvetica", 7)
        c.drawString(30, h - 22, "Volume III: Drawings")
        c.drawRightString(w - 30, h - 22, NOTICE)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(30, 40, title)

    a = start
    while a < end:
        b = min(end, a + sheet_m)
        frame(f"PLAN AND PROFILE FROM KM {km(a)} TO KM {km(b)}")
        # the road in plan: a line with a tick every 200 m
        c.setLineWidth(1.2)
        c.line(60, h - 160, w - 60, h - 160)
        c.setFont("Helvetica", 6)
        for i, t in enumerate(range(int(a), int(b) + 1, 200)):
            x = 60 + (w - 120) * (t - a) / sheet_m
            c.line(x, h - 156, x, h - 164)
            c.drawCentredString(x, h - 150, km(t))
        on_sheet = [s for s in structures if a <= s["ch"] < b]
        c.setFont("Helvetica-Bold", 8)
        c.drawString(60, h - 230, "STRUCTURE DETAIL")
        c.setFont("Helvetica", 7)
        cols = [60, 140, 220, 300, 380, 470, 580, 690]
        heads = ["EXISTING CH.", "PROPOSED CH.", "EXISTING TYPE", "PROPOSED TYPE", "EXISTING", "PROPOSAL", "EXISTING SPAN", "PROPOSED SPAN"]
        for x, t in zip(cols, heads):
            c.drawString(x, h - 244, t)
        y = h - 260
        for s in on_sheet:
            e = existing.get(s["ch"])
            cells = [
                km(e["ech"]) if e else "-", km(s["ch"]), SHORT.get(e["type"], "S.C") if e else "-", SHORT[s["type"]],
                "DISMANTLE" if e else "-", "RE-CONS." if e else "NEW CONS.", f"{e['n']}X{e['span']:.1f} M" if e else "-",
                _drawing_span(s),
            ]
            for x, t in zip(cols, cells):
                c.drawString(x, y, t)
            y -= 12
        c.showPage()
        a = b

    for s in structures:
        if s["type"] not in GAD_TYPES:
            continue
        frame(f"GENERAL ARRANGEMENT DRAWING OF {TYPE_NAMES[s['type']].split(' (')[0].upper()} AT KM {km(s['ch'])}")
        # elevation: deck and piers
        span_pt = min(120.0, (w - 200) / max(1, s["n"]))
        x0, deck = 100, h / 2
        c.setLineWidth(2)
        c.line(x0, deck, x0 + span_pt * s["n"], deck)
        c.setLineWidth(1)
        for i in range(s["n"] + 1):
            c.line(x0 + span_pt * i, deck, x0 + span_pt * i, deck - 60)
        c.setFont("Helvetica", 8)
        c.drawString(w - 330, 150, f"SPAN ARRANGEMENT : {_drawing_span(s)}")
        c.drawString(w - 330, 138, f"TOTAL LENGTH : {s['length']:.2f} M")
        c.drawString(w - 330, 126, f"OVERALL WIDTH : {s['width']:.1f} M")
        if s.get("vc"):
            c.drawString(w - 330, 114, f"VERTICAL CLEARANCE : {s['vc']:.1f} M")
        c.showPage()
    c.save()


FILES = {
    "schedule_a": ("Schedule A (Site of the Project).pdf", write_schedule_a),
    "schedule_b": ("Schedule B (Development of the Project Highway).pdf", write_schedule_b),
    "schedule_c": ("Schedule C (Project Facilities).pdf", write_schedule_c),
    "schedule_d": ("Schedule D (Specifications and Standards).pdf", write_schedule_d),
    "main_report": ("DPR Main Report.pdf", write_main_report),
    "cost_estimate": ("Cost Estimate and BOQ.xlsx", write_cost_estimate),
    "curve_report": ("Curve Report (Horizontal and Vertical).xlsx", write_curve_report),
    "drawings": ("Volume III Drawings (Plan and Profile, GAD).pdf", write_drawings),
}


def write_package(views: dict[str, dict[str, Any]], out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    for key, (filename, writer) in FILES.items():
        writer(views[key], os.path.join(out_dir, filename))
    any_view = views["schedule_b"]
    write_kml(os.path.join(out_dir, "Alignment.kml"), [tuple(p) for p in any_view["alignment"]], "Project centre line")
