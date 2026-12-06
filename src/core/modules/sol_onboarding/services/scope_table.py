"""Reads the table of a list of accredited tests cell by cell, from the drawn cell borders of its PDF pages."""

import re
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise

from pdfminer.high_level import extract_pages
from pdfminer.layout import LTLine, LTRect, LTTextLine

from odoo.addons.sol_onboarding.services.parsing import ENGLISH_START, clean_text

# Borders closer than this, in points, are one border: a cell border is often drawn as a thin rectangle.
SNAP = 2
# Each column is found by its heading, in Vietnamese or in English.
HEADINGS = {
    "material": ("vật liệu", "Materials"),
    "test": ("phép thử", "specific tests"),
    "limit": ("Giới hạn", "Limit"),
    "methods": ("Phương pháp", "Test method"),
}
FIELD_VI = re.compile(r"Lĩnh vực thử nghiệm\s*:\s*(\S.*)")
FIELD_EN = re.compile(r"Field of testing\s*:\s*(\S.*)")
# Latin letters only Vietnamese uses, composed (NFC).
VIETNAMESE = re.compile(r"[ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝàáâãèéêìíòóôõùúýĂăĐđĨĩŨũƠơƯưẠ-ỹ]")
# Symbol-font characters that a PDF maps to the private use area, such as U+F07E for the range sign ~.
SYMBOL_FONT = {code: code - 0xF000 for code in range(0xF020, 0xF100)}
NUMBER = re.compile(r"\d+")
# The most pages read, and the most layout objects a page may hold before it is skipped, so that a hostile PDF cannot
# keep the reader busy. The longest list on BoA has 78 pages; a page of a list holds a few hundred objects.
MAX_PAGES = 150
MAX_PAGE_OBJECTS = 20000


@dataclass(frozen=True)
class ScopeRow:
    number: int
    field_vi: str  # field of testing heading, e.g. "Hóa"
    field_en: str  # e.g. "Chemical"
    material_vi: str
    material_en: str
    test_vi: str
    test_en: str
    limit: str  # free text, whitespace collapsed
    methods: str  # the method cell's text; codes are read by the adapter


def read_scope_rows(body: bytes) -> list[ScopeRow]:
    """The numbered rows of every table with the material, test, limit and method headings. A row whose material
    cell is empty keeps the material of the row above, also across a page break."""
    try:
        return list(_rows(extract_pages(BytesIO(body), maxpages=MAX_PAGES)))
    except Exception:  # fetched and uploaded PDFs are untrusted: any reader failure means no rows
        return []


def _rows(pages):
    field = material = ("", "")
    for page in pages:
        lines, horizontals, verticals = _layout(page)
        table = _table(lines, horizontals, verticals)
        events = [*_fields(lines), *((top, "row", cells) for top, cells in table)]
        for _y, kind, value in sorted(events, key=lambda event: -event[0]):
            if kind in ("vi", "en"):
                # A field heading ends the material above it.
                field = (value, field[1]) if kind == "vi" else (field[0], value)
                material = ("", "")
            else:
                number, cells = value
                # A lone number in a material cell is a leftover mark of the source, such as a revision number.
                material_lines = [line for line in cells["material"] if not line.isdigit()]
                material = _split(material_lines) if material_lines else material
                yield ScopeRow(
                    number,
                    *field,
                    *material,
                    *_split(cells["test"]),
                    " ".join(cells["limit"]),
                    " ".join(cells["methods"]),
                )


# Text lines, horizontal borders (x0, x1, y) and vertical borders (x, y0, y1) of a page; nothing for a page with
# more layout objects than MAX_PAGE_OBJECTS.
def _layout(page):
    lines, horizontals, verticals = [], [], []
    stack = list(page)
    seen = 0
    while stack:
        item = stack.pop()
        seen += 1
        if seen > MAX_PAGE_OBJECTS:
            return [], [], []
        if isinstance(item, LTTextLine):
            lines.append(item)
        elif isinstance(item, (LTRect, LTLine)):
            x0, y0, x1, y1 = item.bbox
            if x1 - x0 > SNAP and y1 - y0 > SNAP and not item.stroke:  # a filled box, such as a text background
                continue
            if x1 - x0 > SNAP:
                horizontals += [(x0, x1, y0), (x0, x1, y1)]
            if y1 - y0 > SNAP:
                verticals += [(x0, y0, y1), (x1, y0, y1)]
        elif hasattr(item, "__iter__"):
            stack.extend(item)
    return lines, horizontals, verticals


# Positions within SNAP of the one before are one position.
def _snap(values):
    snapped = []
    for value in sorted(values):
        if not snapped or value - snapped[-1] > SNAP:
            snapped.append(value)
    return snapped


def _text(lines) -> list[str]:
    ordered = sorted(lines, key=lambda line: (-line.y1, line.x0))
    return [text for text in (clean_text(line.get_text().translate(SYMBOL_FONT)) for line in ordered) if text]


# Each numbered row of the page's table as (top, (number, {column: lines of its cell})); a cell spans every row
# down to the next border drawn across its column.
def _table(lines, horizontals, verticals):
    edges = _snap(x for x, _y0, _y1 in verticals)
    columns = list(pairwise(edges))

    def cells(x0, x1):
        middle = (x0 + x1) / 2
        ys = _snap(y for left, right, y in horizontals if left <= middle <= right)[::-1]
        return list(pairwise(ys))

    def inside(line, x0, x1, top, bottom):
        x, y = (line.x0 + line.x1) / 2, (line.y0 + line.y1) / 2
        return x0 <= x <= x1 and bottom <= y <= top

    named = {}
    for index, (x0, x1) in enumerate(columns):
        for top, bottom in cells(x0, x1):
            heading = " ".join(_text(line for line in lines if inside(line, x0, x1, top, bottom))).replace(" ", "")
            name = next(
                (name for name, words in HEADINGS.items() if any(w.replace(" ", "") in heading for w in words)), None
            )
            if name:
                named.setdefault(name, (index, bottom))
                break
    if len(named) < len(HEADINGS) or named["material"][0] == 0:
        return []
    header_bottom = min(bottom for _index, bottom in named.values())
    number_column = columns[named["material"][0] - 1]
    named_cells = {name: (*columns[index], cells(*columns[index])) for name, (index, _bottom) in named.items()}
    rows = []
    left, right = number_column
    for top, bottom in cells(left, right):
        number = NUMBER.match(" ".join(_text(line for line in lines if inside(line, left, right, top, bottom))))
        if top > header_bottom + SNAP or not number:
            continue
        middle = (top + bottom) / 2
        row = {}
        for name, (x0, x1, column_cells) in named_cells.items():
            cell = next(((t, b) for t, b in column_cells if b <= middle <= t), None)
            row[name] = _text(line for line in lines if cell and inside(line, x0, x1, *cell))
        rows.append((top, (int(number.group()), row)))
    return rows


# Field of testing headings above or between the tables, as (y, "vi" or "en", name).
def _fields(lines):
    for line in lines:
        y = (line.y0 + line.y1) / 2
        # A heading's name often is a separate text line on the same baseline.
        same_row = (other for other in lines if abs((other.y0 + other.y1) / 2 - y) <= SNAP and other.x0 >= line.x0)
        text = clean_text(" ".join(other.get_text() for other in sorted(same_row, key=lambda other: other.x0)))
        for kind, pattern in (("vi", FIELD_VI), ("en", FIELD_EN)):
            if found := pattern.match(text):
                yield y, kind, found.group(1)


# A cell's Vietnamese and English text: after a line with Vietnamese letters, English starts at the first line that
# opens like an English test name, or else at the first line without Vietnamese letters, unless it starts in lower
# case and so continues a Vietnamese line; or else at " / ".
def _split(lines: list[str]) -> tuple[str, str]:
    for index in range(1, len(lines)):
        if ENGLISH_START.match(lines[index]) and any(VIETNAMESE.search(line) for line in lines[:index]):
            return " ".join(lines[:index]), " ".join(lines[index:])
    vietnamese = False
    for index, line in enumerate(lines):
        if vietnamese and not VIETNAMESE.search(line) and not line[0].islower():
            return " ".join(lines[:index]), " ".join(lines[index:])
        vietnamese = vietnamese or bool(VIETNAMESE.search(line))
    text = " ".join(lines)
    before, separator, after = text.partition(" / ")
    return (before, after) if separator else (text, text)
