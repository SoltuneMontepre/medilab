"""The amounts and quantities a message writes, read by code before the model acts on it, as the person writes them:
with a dot or a comma between thousands or before decimals, a currency such as ₫, and a scale word such as k or
triệu. A figure that could be read two ways is asked about."""

import re
from decimal import Decimal, InvalidOperation

from odoo.tools.misc import formatLang

from odoo.addons.sol_assistant.services.questions import choice

# The currencies a figure is written with, by how they are written.
CURRENCIES = {
    "₫": "VND",
    "đ": "VND",
    "vnđ": "VND",
    "vnd": "VND",
    "đồng": "VND",
    "$": "USD",
    "usd": "USD",
}
# The scale words a figure is written with, such as 324k or 1,5 triệu.
SCALES = {
    "k": 1_000,
    "nghìn": 1_000,
    "ngàn": 1_000,
    "tr": 1_000_000,
    "triệu": 1_000_000,
    "million": 1_000_000,
    "tỷ": 1_000_000_000,
    "tỉ": 1_000_000_000,
    "billion": 1_000_000_000,
}
CURRENCY_WORDS = "|".join(re.escape(word) for word in sorted(CURRENCIES, key=len, reverse=True))
SCALE_WORDS = "|".join(sorted(SCALES, key=len, reverse=True))
# A figure, not one inside a code, a date or a time: its number, then its scale word and currency, or its currency
# first.
FIGURE = re.compile(
    rf"(?<![\w./\-])(?:(?P<before>\$|vnđ|vnd|usd) ?)?(?P<number>\d+(?:[.,]\d+)*)"
    rf"(?: ?(?P<scale>{SCALE_WORDS})(?![^\W\d_]))?(?: ?(?P<currency>{CURRENCY_WORDS})(?![^\W\d_]))?"
    r"(?![\w/\-]|[.,]\d)",
    re.IGNORECASE,
)


def figures(text, vietnamese):
    """The figures of the text worth reading for the model: those with a currency or a scale word, a group of three
    digits after a separator, or a decimal comma. Each is `text` as written with its `currency` code, and its `value`
    when it reads one way, or its two `readings` otherwise: a dot or comma with three digits after it and no currency
    is a thousands separator in a Vietnamese message for a dot and in another for a comma, and either otherwise.

    >>> figures("Thu 324.775 ₫ và 1,5 triệu", vietnamese=True)
    [{"text": "324.775 ₫", "currency": "VND", "value": 324775}, {"text": "1,5 triệu", "currency": "", "value": 1500000}]
    """
    found = []
    for match in FIGURE.finditer(text or ""):
        number, scale = match["number"], (match["scale"] or "").lower()
        written = (match["currency"] or match["before"] or "").lower()
        currency = CURRENCIES.get(written, "")
        separated = re.search(r"[.,]\d{3}(?!\d)", number) or "," in number
        if not (currency or scale or separated):
            continue
        values = [
            value * SCALES.get(scale, 1) for value in _readings(number, currency, vietnamese) if value is not None
        ]
        if not values:
            continue
        figure: dict = {"text": match.group(0).strip(), "currency": currency}
        if len(values) == 1:
            figure["value"] = _plain(values[0])
        else:
            figure["readings"] = [_plain(value) for value in values]
        found.append(figure)
    return found


def question(env, figure):
    """The question of which reading of a figure the person means, each reading written as their language writes
    numbers, and the readings by the answer that chooses each."""
    labels = {formatLang(env, value, digits=_decimals(value)): value for value in figure["readings"]}
    return choice(env._("Which number do you mean by %(text)s?", text=figure["text"]), list(labels)), labels


def notes(found):
    """The working notes lines of the figures read, for the Act model."""
    clear = [figure for figure in found if "value" in figure]
    if not clear:
        return []
    return [
        "Amounts and quantities as MediLab read them, as plain numbers; pass these numbers as they are:",
        *(
            f'- "{figure["text"]}": {figure["value"]}{" " + figure["currency"] if figure["currency"] else ""}'
            for figure in clear
        ),
    ]


def _readings(number, currency, vietnamese):
    """The values a written number may stand for: one, two when it is not clear, or none when it is no number."""
    dots, commas = number.count("."), number.count(",")
    if not dots and not commas:
        return [_value(number, None)]
    if dots and commas:
        return [_value(number, "." if number.rfind(".") > number.rfind(",") else ",")]
    separator = "." if dots else ","
    groups = number.split(separator)
    if len(groups) > 2:
        return [_value(number, None)] if all(len(group) == 3 for group in groups[1:]) else []
    if len(groups[1]) != 3:
        return [_value(number, separator)]
    if currency or (separator == ".") == vietnamese:
        return [_value(number, None)]
    return [_value(number, None), _value(number, separator)]


def _value(number, decimal):
    """A written number read with `decimal` as its decimal separator, the other one between thousands."""
    thousands = "," if decimal == "." else "."
    plain = number.replace(thousands, "") if decimal else number.replace(".", "").replace(",", "")
    try:
        return Decimal(plain.replace(",", ".") if decimal else plain)
    except InvalidOperation:
        return None


def _plain(value):
    """A value as a plain number: whole when it has no decimals."""
    return int(value) if value == value.to_integral_value() else float(value)


def _decimals(value):
    return 0 if isinstance(value, int) else len(str(value).split(".")[1])
