"""Site verification sheet: the ground findings of a review as a list for the engineer who visits the site.

Ground findings rest on open map data and must be verified on site. This sheet
gives the field engineer, for each one, where to go (chainage, coordinates and a
map link), what the DPR lists nearby, what to check, and blank columns for what
was seen. With a second language every instruction is followed by its
translation, kept only where it holds every number (a chainage or a coordinate
must never change in translation).
"""

from __future__ import annotations

from typing import Any, Callable

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Mm, Pt

from ..chainage import format_chainage
from .letter import _indic
from .dates import review_day

CHECKS = {
    "GT-01": "Is there a watercourse here? Note its width, the flow marks and the high flood level, and photograph it upstream and downstream.",
    "GT-02": "Is there a railway line here? Note the track, the level crossing if any, and the railway's chainage plate.",
    "GT-03": "Is there a road here? Note its class, its width and the traffic, and whether a junction or grade separation is needed.",
}


def site_rows(result: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for o in result["observations"]:
        if o["category"] != "ground" or o.get("status") == "rejected":
            continue
        ground = next((e for e in o["evidence"] if e.get("kind") == "ground" and e.get("lat") is not None), None)
        if ground is None:
            continue
        nearest = next((e for e in o["evidence"] if e.get("kind") == "document"), None)
        rows.append({
            "id": o["id"], "check_id": o["check_id"], "severity": o["severity"], "title": o["title"],
            "chainage": o.get("chainage"), "lat": ground["lat"], "lon": ground["lon"],
            "map": f"https://www.openstreetmap.org/?mlat={ground['lat']:.6f}&mlon={ground['lon']:.6f}#map=17/{ground['lat']:.6f}/{ground['lon']:.6f}",
            "feature": ground.get("value") or "",
            "nearest": f"{nearest['label']}: {nearest['value']}" if nearest else "None listed nearby",
            "check": CHECKS.get(o["check_id"], o["action"]),
            "cost": o.get("cost"),
        })
    rows.sort(key=lambda r: (r["chainage"] if r["chainage"] is not None else 1e12))
    return rows


def _places(n: int) -> str:
    if n == 0:
        return "No place needs verification on site."
    return f"{n} {'place' if n == 1 else 'places'} to verify" + (", in order of chainage." if n > 1 else ".")


def _cost(cost: dict[str, Any]) -> str:
    low, high = cost["low"] / 1e7, cost["high"] / 1e7
    span = f"₹ {low:,.2f} crore" if round(low, 2) == round(high, 2) else f"₹ {low:,.2f} to {high:,.2f} crore"
    return f"If missed, the structure costs {span} at the DPR's rates."


def write_site_sheet(result: dict[str, Any], project: dict[str, Any], path: str,
                     translate: Callable[[str], str | None] | None = None, language: str | None = None) -> int:
    rows = site_rows(result)
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Mm(297), Mm(210)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Mm(12))
    doc.styles["Normal"].font.size = Pt(9)
    doc.add_heading("Site verification sheet", level=1)
    doc.add_paragraph(f"Project: {project['name']}. Review of {review_day(result['generated_at'])}. {_places(len(rows))}")
    intro = ("These locations need verification of a crossing, a mapped boundary or a clearance disclosure. "
             "Go to the coordinates, check what is on the ground, and fill in the last two columns.")
    doc.add_paragraph(intro)
    if translate:
        t = translate(intro)
        if t:
            _indic(doc.add_paragraph(), t)
    table = doc.add_table(rows=1, cols=7)
    table.style = "Table Grid"
    widths = [Mm(8), Mm(30), Mm(48), Mm(55), Mm(70), Mm(30), Mm(32)]
    for cell, text, w in zip(table.rows[0].cells, ["No", "Chainage and position", "On the map", "In the DPR nearby",
                                                     "What to check", "Seen on site", "Engineer, date, photo nos"], widths):
        cell.width = w
        cell.paragraphs[0].add_run(text).bold = True
    for n, r in enumerate(rows, start=1):
        cells = table.add_row().cells
        for cell, w in zip(cells, widths):
            cell.width = w
        cells[0].text = str(n)
        cells[1].text = (f"Ch. {format_chainage(round(r['chainage']))}\n" if r["chainage"] is not None else "") + f"{r['lat']:.5f}, {r['lon']:.5f}\n{r['map']}"
        cells[2].text = r["feature"]
        cells[3].text = r["nearest"]
        cells[4].text = r["check"]
        if translate:
            t = translate(r["check"])
            if t:
                _indic(cells[4].add_paragraph(), t)
        if r["cost"]:
            cells[4].add_paragraph(_cost(r["cost"]))
        cells[5].text = ""
        cells[6].text = ""
    note = doc.add_paragraph()
    note.add_run("Map data © OpenStreetMap contributors (ODbL). Positions are computed from the submitted alignment. "
                 + (f"The {language} text is a machine translation kept only where every number is unchanged." if translate else "")).italic = True
    doc.save(path)
    return len(rows)
