"""Note for approval: one page for the officer who decides on the DPR, in English and optionally a second language.

The observation letter goes to the consultant. This note goes up the file: what
was reviewed, what was found, what the reviewing officer decided, what changed
since the last submission, and a drafted recommendation for the approving
officer to accept or change. Every figure comes from the review and the
decision log; the recommendation follows a fixed rule, stated in the note.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Callable

from docx import Document
from docx.shared import Mm, Pt

from ..chainage import format_chainage
from ..checks.base import indian
from ..models import SEVERITIES
from .letter import _indic
from .dates import review_day

SEVERITY_WORD = {"critical": "critical", "major": "major", "minor": "minor", "advisory": "advisory"}


def _rupees(value: float) -> str:
    v = abs(value)
    if v >= 1e7:
        return f"Rs {v / 1e7:,.2f} crore"
    if v >= 1e5:
        return f"Rs {v / 1e5:,.2f} lakh"
    return f"Rs {indian(round(v))}"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def paragraphs(result: dict[str, Any], review: dict[str, Any], project: dict[str, Any],
               change: dict[str, Any] | None = None, claims: dict[str, Any] | None = None) -> list[tuple[str, str]]:
    """The note as (kind, text) pairs: kind is heading, para or item. Pure, so that it can be tested and translated."""
    obs = [o for o in result["observations"]]
    decided = Counter(o.get("status", "pending_review") for o in obs)
    live = [o for o in obs if o.get("status") != "rejected"]
    sev = Counter(o["severity"] for o in live)
    cov = result["coverage"]
    p = result["project"]
    nh = re.sub(r"^\s*N\.?\s*H\.?\s*[-:]?\s*", "", str(p.get("nh_number") or project.get("particulars", {}).get("nh_number") or ""), flags=re.I).strip().upper()
    consultant = project.get("particulars", {}).get("consultant")
    out: list[tuple[str, str]] = [
        ("heading", f"Note for approval: review of the DPR, submission R{review['revision']}"),
        ("para", f"Project: {project['name']}. National Highway: {('NH-' + nh) if nh else 'not stated'}." + (f" DPR consultant: {consultant}." if consultant else "")),
        ("para", f"Submission: {review['label']}. Reviewed on {review_day(result['generated_at'])}."),
        ("heading", "1. Scope of the review"),
        ("para",
         f"{cov['files']} files were read: {cov['pdf_pages_read']} of {cov['pdf_pages']} PDF pages and {cov['sheets']} worksheets. "
         f"{cov['checks_run']} checks examined {indian(cov['items_examined'])} items: arithmetic, the estimate's formulas, the quantity "
         f"take-off, agreement between volumes, the design codes, completeness, and the crossings of the alignment on the ground."
         + (f" {_plural(cov['pdf_pages'] - cov['pdf_pages_read'], 'page')} could not be read by machine and {'needs' if cov['pdf_pages'] - cov['pdf_pages_read'] == 1 else 'need'} a manual check." if cov['pdf_pages'] > cov['pdf_pages_read'] else "")),
        ("heading", "2. Observations"),
        ("para",
         f"{_plural(len(obs), 'observation')} {'was' if len(obs) == 1 else 'were'} raised. The reviewing officer accepted {decided['accepted']}, rejected "
         f"{decided['rejected']} and referred {decided['referred']}; {decided['pending_review']} {'awaits' if decided['pending_review'] == 1 else 'await'} a decision. "
         f"Excluding rejected ones: " + ", ".join(f"{sev[s]} {SEVERITY_WORD[s]}" for s in SEVERITIES) + "."),
    ]
    moved = [o for o in live if o.get("impact")]
    net = sum(o["impact"]["amount"] for o in moved)
    if moved and round(net):
        out.append(("para", f"{_plural(len(moved), 'arithmetic error')} that stand{'s' if len(moved) == 1 else ''} "
                            f"{'overstate' if net > 0 else 'understate'}{'s' if len(moved) == 1 else ''} the estimate by {_rupees(net)}."))
    all_serious = [o for o in live if o["severity"] == "critical"]
    serious = all_serious[:8]
    if serious:
        out.append(("para", "Critical observations:"))
        for o in serious:
            where = f" (Ch. {format_chainage(round(o['chainage']))})" if o.get("chainage") is not None else ""
            state = {"accepted": "accepted", "referred": "referred"}.get(o.get("status", ""), "pending")
            out.append(("item", f"{o['title'].rstrip('.')}{where} [{o['check_id']}, {state}]"))
        if len(all_serious) > len(serious):
            out.append(("para", f"...and {len(all_serious) - len(serious)} more in the register."))
    if change:
        out += [
            ("heading", f"3. Compliance since R{change['from']['revision']}"),
            ("para",
             f"Of the observations on R{change['from']['revision']}, {len(change['resolved'])} are resolved and "
             f"{len(change['persisting']) + len(change.get('changed', []))} are found again"
             + (f" ({len(change['changed'])} with changed figures)" if change.get("changed") else "")
             + f"; {len(change['new'])} {'is' if len(change['new']) == 1 else 'are'} new in this submission."),
        ]
        if claims and claims.get("replies"):
            nb = claims["counts"].get("not_borne_out", 0)
            out.append(("para",
                        f"The consultant replied to {_plural(claims['replies'], 'observation')}. "
                        + (f"{_plural(nb, 'observation')} replied as complied {'is' if nb == 1 else 'are'} found again in this submission." if nb else "Every reply of compliance is borne out.")))
    n = "4" if change else "3"
    standing = [o for o in live if o["severity"] in ("critical", "major") and o.get("status") != "referred"]
    pending_serious = len(standing)
    by = {s: sum(1 for o in standing if o["severity"] == s) for s in ("critical", "major")}
    referred = sum(1 for o in live if o["severity"] in ("critical", "major") and o.get("status") == "referred")
    if standing:
        counts = " and ".join(f"{by[s]} {s}" for s in ("critical", "major") if by[s])
        rec = (f"The DPR may be returned to the consultant for compliance with {counts} "
               f"observation{'s' if pending_serious > 1 else ''}, with the observation letter, before it is considered for approval.")
    elif referred:
        rec = (f"Every critical or major observation that stands is referred ({referred}). The DPR may be considered once the "
               "referred observations are settled, subject to the minor and advisory observations being addressed in the final DPR.")
    else:
        rec = ("No critical or major observation stands. The DPR may be considered for approval, subject to the minor and "
               "advisory observations being addressed in the final DPR.")
    out += [
        ("heading", f"{n}. Recommendation"),
        ("para", rec),
        ("para",
         "Rule followed: the DPR is returned while any critical or major observation is accepted or awaits a decision. "
         f"{_plural(pending_serious, 'critical or major observation')} {'is' if pending_serious == 1 else 'are'} in that state."),
        ("note", "The observations are machine-generated and were reviewed by the officer. The recommendation is a draft for the approving officer."),
    ]
    return out


def write_note(parts: list[tuple[str, str]], path: str, translate: Callable[[str], str] | None = None,
               language: str | None = None) -> None:
    doc = Document()
    section = doc.sections[0]
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Mm(20))
    doc.styles["Normal"].font.size = Pt(10.5)
    for kind, text in parts:
        if kind == "heading":
            doc.add_heading(text, level=1 if text.startswith("Note for approval") else 2)
        elif kind == "item":
            doc.add_paragraph(text, style="List Bullet")
        elif kind == "note":
            doc.add_paragraph().add_run(text).italic = True
        else:
            doc.add_paragraph(text)
        if translate and kind != "note":
            other = translate(text)
            if other and other != text:
                _indic(doc.add_paragraph(style="List Bullet" if kind == "item" else None), other, bold=kind == "heading")
    if translate:
        doc.add_paragraph().add_run(
            f"The {language or 'second-language'} text is a machine translation, kept only where it holds every number of "
            "the English. The English text governs."
        ).italic = True
    doc.save(path)
