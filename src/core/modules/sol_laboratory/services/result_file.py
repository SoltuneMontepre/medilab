"""Reading a measured value from the table a machine or a worksheet saves as text: one header row, then one row per
measurement."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass

from odoo.addons.sol_laboratory.constants.result_files import DECIMAL_COMMA, ENCODINGS

# A number as a result file writes it, after its decimal separator is made a point: a sign, digits and decimals.
NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")


@dataclass(frozen=True)
class Cell:
    """A cell of the value column on a row of the sample, with the row's line number in the file, header first."""

    line: int
    text: str


def normal_name(text):
    """A column name compared without diacritics, letter case or punctuation, so "Nồng độ (ppb)" is "nong_do_ppb"."""
    plain = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.sub(r"[^0-9a-z]+", "_", plain.lower()).strip("_")


def normal_code(text):
    """A lab code compared by its letters and digits only, so an instrument that writes PTN-26-11-0006 matches
    PTN.26.11.0006."""
    return re.sub(r"[^0-9A-Z]", "", normal_name(text).upper())


def decode(data):
    """The text of the file, in the first encoding it reads in; None when it is not text."""
    for encoding in ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def cells(text, delimiter, sample_column, value_column, lab_code):
    """The cells of the value column on the rows whose sample column holds the lab code. Raises KeyError naming a
    column the header lacks."""
    rows = csv.reader(io.StringIO(text), delimiter=delimiter)
    names = [normal_name(name) for name in next(rows, [])]
    positions = {}
    for column in (sample_column, value_column):
        key = normal_name(column)
        if key not in names:
            raise KeyError(column)
        positions[column] = names.index(key)
    code = normal_code(lab_code)
    found = []
    for line, row in enumerate(rows, start=2):
        sample_at, value_at = positions[sample_column], positions[value_column]
        if len(row) > max(sample_at, value_at) and normal_code(row[sample_at]) == code:
            found.append(Cell(line, row[value_at].strip()))
    return found


def number(text, decimal_separator):
    """The value and how many decimals it is written with, such as (3.02, 2) for "3,02" with a decimal comma; None when
    the text is not a number, such as "<0.05" or "ND"."""
    plain = text.replace(" ", "").replace(" ", "")
    if decimal_separator == DECIMAL_COMMA:
        plain = plain.replace(".", "").replace(",", ".")
    else:
        plain = plain.replace(",", "")
    if not NUMBER.match(plain):
        return None
    decimals = len(plain.split(".", 1)[1]) if "." in plain else 0
    return float(plain), decimals
