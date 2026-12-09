"""Writes a one-page PDF that holds only a picture, like a scanned page: no text layer.

    python scan_pdf.py out.pdf
"""

import sys

from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

page = canvas.Canvas(sys.argv[1], pagesize=A4)
page.drawImage(ImageReader(Image.new("RGB", (400, 300), "white")), 50, 400, width=400, height=300)
page.showPage()
page.save()
