#!/bin/zsh
# Build the proposal DOCX, convert to PDF with LibreOffice, and write page PNGs plus a contact sheet for checking.
set -e
W="$(cd "$(dirname "$0")" && pwd)"
O="$W/.."
cd "$W" && node build.js
soffice --headless --convert-to pdf --outdir "$O" "$O/Dharatal_Proposal.docx" >/dev/null 2>&1
mkdir -p "$W/check" && rm -f "$W"/check/page-*.png(N)
python3 - "$W/check" "$O/Dharatal_Proposal.pdf" <<'PY'
import sys, pymupdf
from PIL import Image
out, pdf = sys.argv[1], sys.argv[2]
d = pymupdf.open(pdf); print("pages", len(d))
ims = []
for i, p in enumerate(d):
    f = f"{out}/page-{i+1}.png"; p.get_pixmap(dpi=80).save(f); ims.append(Image.open(f))
w, h = ims[0].size; cols = 4; rows = (len(ims) + cols - 1) // cols
s = Image.new("RGB", (w * cols, h * rows), "white")
for k, im in enumerate(ims): s.paste(im, ((k % cols) * w, (k // cols) * h))
s.save(f"{out}/sheet.png")
PY
