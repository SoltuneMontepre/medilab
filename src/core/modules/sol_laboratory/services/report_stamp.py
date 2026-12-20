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
from odoo.tools.pdf import PdfFileReader, PdfFileWriter, PdfReadError, generic

# The marker of a report's box: this prefix and the report's id.
MARKER_PREFIX = "MEDILABSIGNATURES"
# The marker a filled DOCX prints, in tiny white text on a line of its own, where the approvers and the box of the
# report's signatures start: this prefix and digits of the document's own, so no text of the report is taken for it.
# It shows the page they start on and is removed from the prepared PDF.
START_MARKER_PREFIX = "MEDILABSIGNING"
START_MARKER_DIGITS = 16
# The longest a marker prints, in points.
MARKER_WIDTH = 80.0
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
# The smallest font size a long line of a signature shrinks to before it is cut short.
MIN_FONT_SIZE = 5.0


class SignatureBoxMissing(Exception):
    """The PDF has no box with the report's marker."""


class ReportStampFailed(Exception):
    """The PDF or a signature image could not be stamped."""


def marker(report_id):
    """The marker of the report's signature box."""
    return f"{MARKER_PREFIX}{report_id}"


def box_size():
    """Width and height of the box, in points."""
    return BOX_WIDTH_TWIPS / 20, BOX_HEIGHT_TWIPS / 20


def find_box(pdf, report_marker):
    """The page index and the rectangle (left, bottom, right, top), in points, of the box with the marker."""
    try:
        found = _find_marker(_pages(pdf), report_marker)
    except (PdfReadError, ValueError, KeyError, TypeError) as error:
        raise SignatureBoxMissing(str(error)) from None
    if not found:
        raise SignatureBoxMissing(report_marker)
    index, x, y = found
    width, height = box_size()
    left, top = x - MARKER_LEFT, y + MARKER_TOP
    return index, (round(left, 2), round(top - height, 2), round(left + width, 2), round(top, 2))


def start_marker(sha256):
    """The marker of where the signatures of a document start, from the SHA-256 of the document it is first put in."""
    return f"{START_MARKER_PREFIX}{sha256[:START_MARKER_DIGITS].upper()}"


def start_page(pdf, marker_text):
    """The index of the page the approvers and the box of the report's signatures start on, or None when the PDF does
    not print the marker."""
    try:
        found = _find_marker(_pages(pdf), marker_text)
    except (PdfReadError, ValueError, KeyError, TypeError):
        return None
    return found[0] if found else None


def without_start_marker(pdf, marker_text):
    """The PDF without the text of the marker of where its signatures start, wherever it prints it; the same PDF when
    it has none or cannot be read."""
    try:
        pages = _pages(pdf)
        found = [_marker_positions(page, marker_text) for page in pages]
        if not any(found):
            return pdf
        writer = PdfFileWriter()
        for page, positions in zip(pages, found, strict=True):
            for x, y in positions:
                # The marker has a line of its own, so nothing else is drawn there.
                _clear_box_text(page, (x - 0.5, y - 0.5, x + MARKER_WIDTH, y + 0.5))
            writer.add_page(page)
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()
    except (PdfReadError, IndexError, OSError, ValueError, KeyError, TypeError):
        return pdf


def _pages(pdf):
    return list(PdfFileReader(io.BytesIO(pdf), strict=False).pages)


def _find_marker(pages, marker_text):
    """The page index and the position, in points, of where the marker starts, or None when no page prints it."""
    for index, page in enumerate(pages):
        found = _marker_positions(page, marker_text)
        if found:
            return index, *found[0]
    return None


def _marker_positions(page, report_marker):
    """Where each print of the marker on the page starts, in points, in the order the page draws them."""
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
        return []
    joined, starts = "", []
    for text, x, y in pieces:
        starts.append((len(joined), x, y))
        joined += text
    found = []
    position = joined.find(report_marker)
    while position >= 0:
        start = max((entry for entry in starts if entry[0] <= position), key=lambda entry: entry[0])
        found.append((start[1], start[2]))
        position = joined.find(report_marker, position + len(report_marker))
    return found


def stamp(pdf, page_index, box, rows):
    """The PDF with the rows drawn inside the box of the page, top down: each row a signature image (PNG bytes, or
    None) on the left and its lines of text on the right. Rows share the box's height evenly, and the box's marker text
    is removed from the page stream."""
    try:
        reader = PdfFileReader(io.BytesIO(pdf), strict=False)
        pages = list(reader.pages)
        target_page = pages[page_index] if page_index >= 0 else pages[len(pages)]
        writer = PdfFileWriter()
        for page in pages:
            if page is target_page:
                _clear_box_text(page, box)
                page.merge_page(_overlay(page, box, rows))
            writer.add_page(page)
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()
    except (PdfReadError, IndexError, OSError, ValueError, KeyError, TypeError) as error:
        raise ReportStampFailed(str(error)) from error


def _clear_box_text(page, box):
    left, bottom, right, top = box
    contents = page.get_contents()
    if contents is None:
        return
    stream = generic.ContentStream(contents, page.pdf)
    state = _PdfTextState()
    kept = []
    for operands, operator in stream.operations:
        if state.advance(operands, operator):
            x, y = state.position()
            if left <= x <= right and bottom <= y <= top:
                continue
        kept.append((operands, operator))
    stream.operations = kept
    page.replace_contents(stream)


def _multiply_matrix(first, second):
    return [
        first[0] * second[0] + first[1] * second[2],
        first[0] * second[1] + first[1] * second[3],
        first[2] * second[0] + first[3] * second[2],
        first[2] * second[1] + first[3] * second[3],
        first[4] * second[0] + first[5] * second[2] + second[4],
        first[4] * second[1] + first[5] * second[3] + second[5],
    ]


class _PdfTextState:
    """Tracks where each text operator of a PDF page stream draws on the page."""

    def __init__(self):
        self.ctm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        self.tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        self.tlm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        self.leading = 0.0
        self.stack = []

    def advance(self, operands, operator):
        handler = _STATE_HANDLERS.get(operator)
        if handler:
            handler(self, operands)
            return False
        if operator in (b"'", b'"'):
            if operator == b'"':
                self.leading = float(operands[0])
            self._next_line()
        return operator in (b"Tj", b"TJ", b"'", b'"')

    def position(self):
        return (
            self.tm[4] * self.ctm[0] + self.tm[5] * self.ctm[2] + self.ctm[4],
            self.tm[4] * self.ctm[1] + self.tm[5] * self.ctm[3] + self.ctm[5],
        )

    def _push(self, _operands):
        self.stack.append((self.ctm, self.leading))

    def _pop(self, _operands):
        if self.stack:
            self.ctm, self.leading = self.stack.pop()

    def _concat(self, operands):
        self.ctm = _multiply_matrix([float(value) for value in operands], self.ctm)

    def _begin_text(self, _operands):
        self.tm = self.tlm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]

    def _set_leading(self, operands):
        self.leading = float(operands[0])

    def _set_matrix(self, operands):
        self.tm = self.tlm = [float(value) for value in operands]

    def _move_text(self, operands):
        tx, ty = float(operands[0]), float(operands[1])
        self.tm = self.tlm = _multiply_matrix([1.0, 0.0, 0.0, 1.0, tx, ty], self.tlm)

    def _move_text_leading(self, operands):
        self.leading = -float(operands[1])
        self._move_text(operands)

    def _next_line(self, _operands=None):
        self.tm = self.tlm = _multiply_matrix([1.0, 0.0, 0.0, 1.0, 0.0, -self.leading], self.tlm)


_STATE_HANDLERS = {
    b"q": _PdfTextState._push,
    b"Q": _PdfTextState._pop,
    b"cm": _PdfTextState._concat,
    b"BT": _PdfTextState._begin_text,
    b"TL": _PdfTextState._set_leading,
    b"Tm": _PdfTextState._set_matrix,
    b"Td": _PdfTextState._move_text,
    b"TD": _PdfTextState._move_text_leading,
    b"T*": _PdfTextState._next_line,
}


def _overlay(page, box, rows):
    width, height = float(page.mediabox.width), float(page.mediabox.height)
    left, bottom, right, top = box
    output = io.BytesIO()
    drawing = canvas.Canvas(output, pagesize=(width, height))
    # Covers the box area before drawing the rows inside it.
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
        line_top = row_top - (row_height - len(lines) * size * 1.25) / 2
        for line_number, line in enumerate(lines):
            text, line_size = _fit(line, font, size, text_width)
            drawing.setFont(font, line_size)
            drawing.drawString(text_left, line_top - (line_number + 1) * size * 1.25 + size * 0.25, text)
    drawing.save()
    return PdfFileReader(io.BytesIO(output.getvalue())).pages[0]


def _fit(text, font, size, width):
    """The text and its font size within the width: a smaller size down to MIN_FONT_SIZE, then the text cut short."""
    natural = pdfmetrics.stringWidth(text, font, size)
    if natural <= width:
        return text, size
    # Widths grow with the size, so the scaled text fits; measuring it again could cut it over a rounding error.
    scaled = size * width / natural
    if scaled >= min(size, MIN_FONT_SIZE):
        return text, scaled
    size = min(size, MIN_FONT_SIZE)
    while text and pdfmetrics.stringWidth(f"{text}…", font, size) > width:
        text = text[:-1]
    return f"{text}…", size


def _font():
    if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        try:
            pdfmetrics.registerFont(TTFont(FONT_NAME, file_path(FONT_FILE)))
        except OSError:
            return "Helvetica"
    return FONT_NAME
