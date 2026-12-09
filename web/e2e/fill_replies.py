"""Fills the consultant's reply columns of an exported register, as a consultant would.

    python fill_replies.py register.xlsx returned.xlsx '{"<observation id>": "Complied", ...}'
"""

import json
import sys

from openpyxl import load_workbook

source, target, claims = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
wb = load_workbook(source)
ws = wb["Observations"]
head = [c.value for c in ws[1]]
col_id, col_reply, col_pos = (head.index(h) + 1 for h in ("Id", "Consultant's reply", "Consultant's position"))
for row in range(2, ws.max_row + 1):
    oid = ws.cell(row=row, column=col_id).value
    if oid in claims:
        ws.cell(row=row, column=col_reply).value = f"Corrected in the resubmission ({claims[oid]})."
        ws.cell(row=row, column=col_pos).value = claims[oid]
wb.save(target)
