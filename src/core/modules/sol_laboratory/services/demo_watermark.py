"""Stamps the demo watermark on the pages of a PDF printed from demo data.

The watermark is two lines, Vietnamese then English, drawn large, light and see-through along the diagonal of each
page as the page shows. It is drawn in a form XObject of its own, so the text a page draws itself stays the only text
of the page's content stream: the markers of a report's signature box are found and cleared as they were. Each stamped page keeps a
key of its own, so a PDF passed through again, or merged with others, is stamped once. A digitally signed PDF is
returned as it is, as any change would break its signature."""

import io
import logging
import math

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from odoo.tools.pdf import PdfFileReader, PdfFileWriter, PdfReadError, generic

from odoo.addons.sol_laboratory.services import report_stamp

_logger = logging.getLogger(__name__)

LINES = ("BẢN DEMO – KHÔNG CÓ GIÁ TRỊ PHÁP LÝ", "DEMO COPY – NO LEGAL VALIDITY")
# The key of each page that carries the watermark.
PAGE_KEY = "/MedilabDemoWatermark"
# What every digitally signed PDF holds: the byte range its signature covers.
SIGNED = b"/ByteRange"
FORM_NAME = "MedilabDemoWatermark"
# Share of the page's diagonal the longer line spans, so both lines stay inside the page.
SPAN = 0.68
MAX_FONT_SIZE = 44.0
LEADING = 1.35
COLOR = (0.75, 0.1, 0.1)
ALPHA = 0.22


def stamp(pdf):
    """The PDF with the watermark on each page that does not carry it yet. The same bytes when every page carries it,
    when the PDF is digitally signed or when it cannot be read."""
    if SIGNED in pdf:
        return pdf
    try:
        pages = list(PdfFileReader(io.BytesIO(pdf), strict=False).pages)
        if all(PAGE_KEY in page for page in pages):
            return pdf
        overlays = {}
        writer = PdfFileWriter()
        for page in pages:
            if PAGE_KEY not in page:
                page.merge_page(_overlay(page, overlays))
                page[generic.NameObject(PAGE_KEY)] = generic.BooleanObject(True)
            writer.add_page(page)
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()
    except (PdfReadError, IndexError, OSError, ValueError, KeyError, TypeError) as error:
        _logger.warning("The demo watermark could not be stamped on a PDF: %s", error)
        return pdf


def _overlay(page, overlays):
    """A page of the size of the page with the watermark across it, made once for each size and rotation."""
    box = page.cropbox
    left, bottom, width, height = float(box.left), float(box.bottom), float(box.width), float(box.height)
    rotation = int(page.get("/Rotate", 0) or 0) % 360
    size_key = (left, bottom, width, height, rotation)
    if size_key not in overlays:
        overlays[size_key] = _draw(left, bottom, width, height, rotation)
    return overlays[size_key]


def _draw(left, bottom, width, height, rotation):
    # A page turned a quarter shows its height as its width; the lines run up its diagonal as it shows.
    shown_width, shown_height = (height, width) if rotation in (90, 270) else (width, height)
    angle = math.degrees(math.atan2(shown_height, shown_width)) + rotation
    font = report_stamp._font()
    widest = max(pdfmetrics.stringWidth(line, font, 1) for line in LINES)
    size = min(MAX_FONT_SIZE, math.hypot(shown_width, shown_height) * SPAN / widest)
    output = io.BytesIO()
    drawing = canvas.Canvas(output, pagesize=(left + width, bottom + height))
    drawing.beginForm(FORM_NAME, left, bottom, left + width, bottom + height)
    drawing.saveState()
    drawing.translate(left + width / 2, bottom + height / 2)
    drawing.rotate(angle)
    drawing.setFillColorRGB(*COLOR)
    drawing.setFont(font, size)
    top = (len(LINES) - 1) * size * LEADING / 2
    for number, line in enumerate(LINES):
        drawing.drawCentredString(0, top - number * size * LEADING - size * 0.35, line)
    drawing.restoreState()
    drawing.endForm()
    # The form's own resources cannot hold the transparency, so the page sets it before drawing the form.
    drawing.saveState()
    drawing.setFillAlpha(ALPHA)
    drawing.doForm(FORM_NAME)
    drawing.restoreState()
    drawing.showPage()
    drawing.save()
    return PdfFileReader(io.BytesIO(output.getvalue())).pages[0]
