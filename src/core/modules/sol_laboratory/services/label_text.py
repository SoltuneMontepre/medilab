"""Texts as small printed labels fit them: whole words on a few lines, measured in the widths of the label's type."""

import unicodedata

# Widths in em of the characters of the labels' sans-serif type (Helvetica metrics); other letters and digits are 0.56.
CHARACTER_WIDTHS = {
    **dict.fromkeys("ijl'|", 0.23),
    **dict.fromkeys(" .,:;!/ftI", 0.28),
    **dict.fromkeys("r-()[]", 0.33),
    **dict.fromkeys("ckvsxyzJ", 0.5),
    **dict.fromkeys("L", 0.56),
    **dict.fromkeys("FTZ", 0.61),
    **dict.fromkeys("ABEKPSVXY", 0.67),
    **dict.fromkeys("wCDHNRU", 0.72),
    **dict.fromkeys("GOQ", 0.78),
    **dict.fromkeys("mM", 0.83),
    **dict.fromkeys("W", 0.94),
    "…": 1.0,
}
DEFAULT_WIDTH = 0.56
# Letters the label's type lacks, such as Vietnamese ư or ố, print in a wider fallback type.
FALLBACK_WIDTH = 0.64
ELLIPSIS = "…"


def text_width(text):
    """The width of the text in em of the label's type."""
    width = 0.0
    for character in text:
        base = unicodedata.normalize("NFD", character)[0]
        if base != character and ord(character) > 0xFF:
            width += FALLBACK_WIDTH
        else:
            width += CHARACTER_WIDTHS.get(base, DEFAULT_WIDTH)
    return width


def fit_lines(text, width, lines):
    """The text as it fits the lines of the given width in em, wrapped at spaces as the label wraps it: shortened to
    whole words ending in "…" when it is longer, so the label never cuts a word."""
    rows = []
    for word in (text or "").split():
        if rows and text_width(f"{rows[-1]} {word}") <= width:
            rows[-1] = f"{rows[-1]} {word}"
        elif len(rows) < lines:
            rows.append(word)
        else:
            kept = rows[-1].split()
            while len(kept) > 1 and text_width(" ".join(kept) + ELLIPSIS) > width:
                kept.pop()
            rows[-1] = " ".join(kept) + ELLIPSIS
            break
    return " ".join(rows)
