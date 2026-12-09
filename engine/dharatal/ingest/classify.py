"""Decide what a document is (Schedule B, Main Report, Cost Estimate ...)."""

from __future__ import annotations

import re

from ..models import Document

DOC_KINDS = {
    "schedule_a": "Schedule A (Site of the Project)",
    "schedule_b": "Schedule B (Development of the Project Highway)",
    "schedule_c": "Schedule C (Project Facilities)",
    "schedule_d": "Schedule D (Specifications and Standards)",
    "main_report": "Main Report",
    "design_report": "Design Report",
    "traffic_report": "Traffic Survey and Analysis Report",
    "pavement_report": "Pavement / Materials Report",
    "geotech_report": "Geotechnical Investigation Report",
    "hydrology_report": "Hydrology and Drainage Report",
    "environment_report": "Environmental / Social Assessment",
    "safety_audit": "Road Safety Audit Report",
    "cost_estimate": "Cost Estimate / BOQ",
    "rate_analysis": "Rate Analysis",
    "curve_report": "Alignment / Curve Report",
    "tcs": "Typical Cross Sections",
    "drawings": "Drawings (Plan & Profile, GAD)",
    "alignment": "Alignment (KML/KMZ)",
    "land_plan": "Land Acquisition Plan",
    "utility": "Utility Relocation Plan",
    "appraisal_note": "Appraisal Committee Papers",
    "unknown": "Unclassified",
}

# Filename patterns, most specific first.
_NAME_RULES: list[tuple[str, str]] = [
    (r"sch(edule)?[\s_\-.]*a\b", "schedule_a"),
    (r"sch(edule)?[\s_\-.]*b\b", "schedule_b"),
    (r"sch(edule)?[\s_\-.]*c\b", "schedule_c"),
    (r"sch(edule)?[\s_\-.]*d\b", "schedule_d"),
    (r"road\s*safety|\brsa\b|safety[\s_]*audit", "safety_audit"),
    (r"rate[\s_]*analysis", "rate_analysis"),
    (r"cost|estimate|\bboq\b|bill[\s_]*of[\s_]*quant", "cost_estimate"),
    (r"curve|alignment[\s_]*report|horizontal|vertical[\s_]*profile", "curve_report"),
    (r"\btcs\b|typical[\s_]*cross", "tcs"),
    (r"traffic", "traffic_report"),
    (r"pavement|material", "pavement_report"),
    (r"geotech|soil[\s_]*invest|bore[\s_]*hole", "geotech_report"),
    (r"hydrolog|drainage", "hydrology_report"),
    (r"environment|\beia\b|\bemp\b|social|\brap\b", "environment_report"),
    (r"land[\s_]*acq|\blap\b|3a|3d", "land_plan"),
    (r"utilit", "utility"),
    (r"patsc|appraisal|\bpib\b|\bsfc\b", "appraisal_note"),
    (r"plan[\s_&]*profile|\bgad\b|drawing|\bp&p\b", "drawings"),
    (r"design[\s_]*report", "design_report"),
    (r"main[\s_]*report|\bdpr\b|project[\s_]*report", "main_report"),
]

_TEXT_RULES: list[tuple[str, str]] = [
    (r"schedule\s*[-–]?\s*a\b[\s\S]{0,200}site of the project", "schedule_a"),
    (r"schedule\s*[-–]?\s*b\b[\s\S]{0,200}development of the project", "schedule_b"),
    (r"schedule\s*[-–]?\s*c\b[\s\S]{0,200}project facilities", "schedule_c"),
    (r"schedule\s*[-–]?\s*d\b[\s\S]{0,200}specifications and standards", "schedule_d"),
    (r"road safety audit", "safety_audit"),
    (r"executive summary|detailed project report", "main_report"),
]


def classify(doc: Document) -> str:
    if doc.format in ("kml", "kmz", "geojson"):
        return "alignment"
    name = doc.name.lower()
    for pattern, kind in _NAME_RULES:
        if re.search(pattern, name):
            return kind
    head = " ".join(p.text for p in doc.pages[:3]).lower()
    for pattern, kind in _TEXT_RULES:
        if re.search(pattern, head):
            return kind
    if doc.format == "xlsx":
        heads = " ".join(" ".join(t.header) for t in doc.tables).lower()
        if "rate" in heads and "amount" in heads:
            return "cost_estimate"
        if "radius" in heads:
            return "curve_report"
    return "unknown"
