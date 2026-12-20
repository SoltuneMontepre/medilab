"""PDFs of reports as ONLYOFFICE or Odoo's report engine render them in tests: a page with a line of text and, when
given, the white marker of the box the signatures of the report are stamped in, or two pages with the white markers of
where the signatures start and of their box."""

import io
import re
import zipfile

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from odoo.addons.sol_laboratory.services.report_stamp import MARKER_PREFIX, START_MARKER_PREFIX

MARKER = re.compile(rf"{MARKER_PREFIX}\d+")
START_MARKER = re.compile(rf"{START_MARKER_PREFIX}[0-9A-F]+")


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


def signing_pdf(marker, start_marker, start, box, baseline=300):
    """A PDF of two pages as ONLYOFFICE renders a report: the page of index start prints the white marker of where the
    approvers and the box of the report's signatures start, and the page of index box prints the box, its marker on
    the baseline."""
    output = io.BytesIO()
    page = canvas.Canvas(output, pagesize=A4, invariant=1)
    for index in range(2):
        page.setFont("Helvetica", 11)
        page.drawString(72, 760, f"prepared report, page {index + 1}")
        page.setFont("Helvetica", 2)
        page.setFillColorRGB(1, 1, 1)
        if index == start:
            page.drawString(72, 720, start_marker)
        if index == box:
            page.drawString(80, baseline, marker)
        page.setFillColorRGB(0, 0, 0)
        page.showPage()
    page.save()
    return output.getvalue()


def marked_pdf(pages):
    """A PDF whose pages each print their (x, y, text) entries in the tiny white text of markers."""
    output = io.BytesIO()
    page = canvas.Canvas(output, pagesize=A4, invariant=1)
    for entries in pages:
        page.setFont("Helvetica", 2)
        page.setFillColorRGB(1, 1, 1)
        for x, y, text in entries:
            page.drawString(x, y, text)
        page.showPage()
    page.save()
    return output.getvalue()


def docx_marker(docx):
    """The marker of the signature box a filled DOCX carries; empty when it carries none."""
    with zipfile.ZipFile(io.BytesIO(docx)) as archive:
        found = MARKER.search(archive.read("word/document.xml").decode())
    return found.group(0) if found else None


def docx_start_marker(docx):
    """The marker of where the signatures start that a filled DOCX carries; None when it carries none."""
    with zipfile.ZipFile(io.BytesIO(docx)) as archive:
        found = START_MARKER.search(archive.read("word/document.xml").decode())
    return found.group(0) if found else None
