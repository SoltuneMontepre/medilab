"""Finds the box a test report's PDF keeps for its own signatures and stamps them in it.

The report_signatures binding, and the built-in report, print a box of a known size with a marker of the report in tiny
white text at its top left corner. Preparing a PDF finds the marker and records the box; once the report's last level
signs, its signatures are drawn inside the box on the same PDF, covering the marker, and nothing else changes."""

import io

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from odoo.tools.misc import file_path
from odoo.tools.pdf import PdfFileReader, PdfFileWriter, PdfReadError

# The marker of a report's box: this prefix and the report's id.
MARKER_PREFIX = "MEDILABSIGNATURES"
# The box, in twentieths of a point as the DOCX gives it: 8.5 cm wide and 4 cm high.
BOX_WIDTH_TWIPS = 4819
BOX_HEIGHT_TWIPS = 2268
# Points between the box's left side and the marker, which starts after the cell's margin, and between the marker's
# baseline and the box's top.
MARKER_LEFT = 5.4
MARKER_TOP = 2.0
# Font size of the marker, in half points.
MARKER_HALF_POINTS = 4
# Bundled with Odoo, with the Vietnamese letters signers' names have.
FONT_NAME = "MediLabNotoSans"
FONT_FILE = "web/static/fonts/sign/NotoSans-Reg.ttf"
PADDING = 3.0


class SignatureBoxMissing(Exception):
    """The PDF has no box with the report's marker."""


def marker(report_id):
    """The marker of the report's signature box."""
    return f"{MARKER_PREFIX}{report_id}"


def box_size():
    """Width and height of the box, in points."""
    return BOX_WIDTH_TWIPS / 20, BOX_HEIGHT_TWIPS / 20


def find_box(pdf, report_marker):
    """The page index and the rectangle (left, bottom, right, top), in points, of the box with the marker."""
    try:
        reader = PdfFileReader(io.BytesIO(pdf), strict=False)
        pages = list(reader.pages)
    except (PdfReadError, ValueError, KeyError, TypeError) as error:
        raise SignatureBoxMissing(str(error)) from None
    width, height = box_size()
    for index, page in enumerate(pages):
        found = _marker_position(page, report_marker)
        if found:
            x, y = found
            left, top = x - MARKER_LEFT, y + MARKER_TOP
            return index, (round(left, 2), round(top - height, 2), round(left + width, 2), round(top, 2))
    raise SignatureBoxMissing(report_marker)


def _marker_position(page, report_marker):
    # The text of the page as it is drawn, with where each piece starts; the marker may be split over pieces.
    pieces = []

    def visit(text, matrix, text_matrix, _font, _size):
        if text:
            x = text_matrix[4] * matrix[0] + text_matrix[5] * matrix[2] + matrix[4]
            y = text_matrix[4] * matrix[1] + text_matrix[5] * matrix[3] + matrix[5]
            pieces.append((text, x, y))

    try:
        page.extract_text(visitor_text=visit)
    except (PdfReadError, ValueError, KeyError, TypeError):
        return None
    joined, starts = "", []
    for text, x, y in pieces:
        starts.append((len(joined), x, y))
        joined += text
    position = joined.find(report_marker)
    if position < 0:
        return None
    start = max((entry for entry in starts if entry[0] <= position), key=lambda entry: entry[0])
    return start[1], start[2]


def stamp(pdf, page_index, box, rows):
    """The PDF with the rows drawn inside the box of the page, top down: each row a signature image (PNG bytes, or
    None) on the left and its lines of text on the right. Rows share the box's height evenly."""
    reader = PdfFileReader(io.BytesIO(pdf), strict=False)
    writer = PdfFileWriter()
    for index, page in enumerate(reader.pages):
        if index == page_index:
            page.merge_page(_overlay(page, box, rows))
        writer.add_page(page)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _overlay(page, box, rows):
    width, height = float(page.mediabox.width), float(page.mediabox.height)
    left, bottom, right, top = box
    output = io.BytesIO()
    drawing = canvas.Canvas(output, pagesize=(width, height))
    # Covers the marker, which is the only thing printed in the box.
    drawing.setFillColorRGB(1, 1, 1)
    drawing.rect(left + 1, bottom + 1, right - left - 2, top - bottom - 2, stroke=0, fill=1)
    drawing.setFillColorRGB(0, 0, 0)
    font = _font()
    row_height = (top - bottom - 2 * PADDING) / max(len(rows), 1)
    image_width = (right - left) * 0.45
    for number, row in enumerate(rows):
        row_top = top - PADDING - number * row_height
        row_bottom = row_top - row_height
        if row.get("image"):
            drawing.drawImage(
                ImageReader(io.BytesIO(row["image"])),
                left + PADDING,
                row_bottom + PADDING,
                width=image_width - 2 * PADDING,
                height=row_height - 2 * PADDING,
                preserveAspectRatio=True,
                anchor="w",
                mask="auto",
            )
        lines = [line for line in row.get("lines", []) if line]
        size = min(9.0, (row_height - 2 * PADDING) / max(len(lines), 1) / 1.25)
        text_left = left + image_width + PADDING
        text_width = right - text_left - PADDING
        drawing.setFont(font, size)
        line_top = row_top - (row_height - len(lines) * size * 1.25) / 2
        for line_number, line in enumerate(lines):
            drawing.drawString(
                text_left, line_top - (line_number + 1) * size * 1.25 + size * 0.25, _fit(line, font, size, text_width)
            )
    drawing.save()
    return PdfFileReader(io.BytesIO(output.getvalue())).pages[0]


def _fit(text, font, size, width):
    if pdfmetrics.stringWidth(text, font, size) <= width:
        return text
    while text and pdfmetrics.stringWidth(f"{text}…", font, size) > width:
        text = text[:-1]
    return f"{text}…"


def _font():
    if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        try:
            pdfmetrics.registerFont(TTFont(FONT_NAME, file_path(FONT_FILE)))
        except (OSError, FileNotFoundError):
            return "Helvetica"
    return FONT_NAME
