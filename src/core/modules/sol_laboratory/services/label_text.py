"""Texts as small printed labels fit them: on a few lines, broken at spaces and after hyphens, measured in the widths of
the labels' type."""

import re
import unicodedata

# Widths in em of the characters of Nimbus Sans, the Helvetica the labels' sans-serif prints in on the Odoo image; a
# letter with diacritics it has, such as ò or ă, is as wide as its base letter, and other characters as a digit.
CHARACTER_WIDTHS = {
    **dict.fromkeys("'", 0.191),
    **dict.fromkeys("ijl", 0.222),
    **dict.fromkeys("|", 0.26),
    **dict.fromkeys("ftI .,:;!/[]ìíîïĩ", 0.278),
    **dict.fromkeys("r-()", 0.333),
    **dict.fromkeys("cksvxyzJ", 0.5),
    **dict.fromkeys("+", 0.584),
    **dict.fromkeys("FTZ", 0.611),
    **dict.fromkeys("ABEKPSVXY&", 0.667),
    **dict.fromkeys("wCDHNRUĐ", 0.722),
    **dict.fromkeys("GOQ", 0.778),
    **dict.fromkeys("mM", 0.833),
    **dict.fromkeys("%", 0.889),
    **dict.fromkeys("W", 0.944),
    "…": 1.0,
}
DEFAULT_WIDTH = 0.556
# Nimbus Sans has the letters up to Latin Extended-A; the others, such as Vietnamese ư or ố, print in DejaVu Sans, whose
# widths are by base letter, a horn keeping its own; other letters are taken as 0.64.
LAST_OWN_CHARACTER = 0x17F
FALLBACK_WIDTHS = {
    **dict.fromkeys("i", 0.278),
    **dict.fromkeys("I", 0.295),
    **dict.fromkeys("y", 0.592),
    **dict.fromkeys("Y", 0.611),
    **dict.fromkeys("oơ", 0.612),
    **dict.fromkeys("a", 0.613),
    **dict.fromkeys("e", 0.615),
    **dict.fromkeys("E", 0.632),
    **dict.fromkeys("uư", 0.634),
    **dict.fromkeys("A", 0.684),
    **dict.fromkeys("U", 0.732),
    **dict.fromkeys("O", 0.787),
    **dict.fromkeys("Ư", 0.858),
    **dict.fromkeys("Ơ", 0.913),
}
FALLBACK_WIDTH = 0.64
HORN = "̛"
ELLIPSIS = "…"
# The pieces of a word a line may end after: each ends with its hyphens, which stay at the end of the line.
WORD_PIECES = re.compile(r"[^-]*-+|[^-]+")


def text_width(text):
    """The width of the text in em of the label's type."""
    return sum(_character_width(character) for character in text)


def _character_width(character):
    decomposed = unicodedata.normalize("NFD", character)
    base = decomposed[0]
    if ord(character) <= LAST_OWN_CHARACTER or character == ELLIPSIS:
        return CHARACTER_WIDTHS.get(character, CHARACTER_WIDTHS.get(base, DEFAULT_WIDTH))
    if HORN in decomposed:
        base = unicodedata.normalize("NFC", base + HORN)
    return FALLBACK_WIDTHS.get(base, FALLBACK_WIDTH)


def fit_lines(text, width, lines):
    """The lines of the given width in em the text prints on, at most that many, broken at spaces and after hyphens. A
    longer text ends with "…" after the last piece of a word that fits; a word wider than a line on its own is cut
    there with "…"."""
    pieces = _pieces(text)
    for index, (piece, spaced) in enumerate(pieces):
        if text_width(piece) > width:
            pieces = [*pieces[:index], (_cut(piece, width), spaced)]
            break
    for count in range(len(pieces), 0, -1):
        shown = pieces[:count]
        if count < len(pieces):
            piece, spaced = shown[-1]
            shown[-1] = (piece.rstrip("-") + ELLIPSIS, spaced)
        rows = _wrapped(shown, width)
        if len(rows) <= lines and all(text_width(row) <= width for row in rows):
            return rows
    return [_cut(pieces[0][0], width)] if pieces else []


def _pieces(text):
    """The pieces of the text a line may end after, each with whether a space comes before it."""
    return [
        (piece, number == 0) for word in (text or "").split() for number, piece in enumerate(WORD_PIECES.findall(word))
    ]


def _wrapped(pieces, width):
    """The pieces on lines as the label wraps them: each line takes the next piece while it fits."""
    rows = []
    for piece, spaced in pieces:
        joined = f"{rows[-1]}{' ' if spaced else ''}{piece}" if rows else piece
        if rows and text_width(joined) <= width:
            rows[-1] = joined
        else:
            rows.append(piece)
    return rows


def _cut(piece, width):
    """The piece shortened by characters to fit the width with "…"."""
    kept = piece.rstrip("-")
    while kept and text_width(kept + ELLIPSIS) > width:
        kept = kept[:-1]
    return kept + ELLIPSIS
