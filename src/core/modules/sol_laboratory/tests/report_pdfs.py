"""PDFs of reports as ONLYOFFICE or Odoo's report engine render them in tests: a page with a line of text and, when
given, the white marker of the box the signatures of the report are stamped in."""

import io
import re
import zipfile

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from odoo.addons.sol_laboratory.services.report_stamp import MARKER_PREFIX

MARKER = re.compile(rf"{MARKER_PREFIX}\d+")


def report_pdf(marker=None, text="prepared report"):
    """The same bytes for the same marker and text."""
    output = io.BytesIO()
    page = canvas.Canvas(output, pagesize=A4, invariant=1)
    page.setFont("Helvetica", 11)
    page.drawString(72, 760, text)
    if marker:
        page.setFont("Helvetica", 2)
        page.setFillColorRGB(1, 1, 1)
        page.drawString(80, 300, marker)
    page.showPage()
    page.save()
    return output.getvalue()


def docx_marker(docx):
    """The marker of the signature box a filled DOCX carries; empty when it carries none."""
    with zipfile.ZipFile(io.BytesIO(docx)) as archive:
        found = MARKER.search(archive.read("word/document.xml").decode())
    return found.group(0) if found else None
