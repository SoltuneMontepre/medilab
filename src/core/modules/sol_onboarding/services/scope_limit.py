"""Reads the limit column of a list of accredited tests: a limit of quantitation or detection, or a measuring range,
each with its unit and, when the column gives several, the analyte or sample type it is for."""

import re
import unicodedata
from dataclasses import dataclass

from odoo.addons.sol_onboarding.services.parameter_rules import BILINGUAL

LOQ = "loq"
LOD = "lod"
RANGE = "range"
BOUND = "bound"

NUMBER = r"[-+]?\s?\d[\d.,]*"
# A value, standing alone after a space, a bracket, a colon or a sign: a range in brackets or not, or one number. A
# number glued to a letter, a slash or a hyphen, such as eLOD50, 1a, 1/ or the 1,1,1- of a compound, is not a value.
VALUE = re.compile(
    rf"(?:(?<=[\s(:≤≥<>])|^)(?P<sign>[≤≥<>]\s*)?"
    rf"(?:\(\s*(?P<low>{NUMBER})\s*[~÷]\s*(?P<high>{NUMBER})\s*\)"
    rf"|(?P<from>{NUMBER})\s*[~÷]\s*(?P<to>{NUMBER})(?![A-Za-z/\d])\s*\)?"
    rf"|(?P<number>{NUMBER})(?![A-Za-z/\d.,-]))"
)
# The unit right after a value, such as mg/kg, %wt, % vol, CFU/100 mL, CFU/ 25g, mg KOH/g, °C, oC, 0C or ‰.
UNIT = re.compile(
    r"\s*(%\s*(?:wt|vol)\b|[0o]\s?C\b|[A-Za-z]+\s+[A-Za-z][\w-]*/[A-Za-z0-9]+"
    r"|[%‰°µμA-Za-z][A-Za-z0-9/.%°µμ-]*(?:\s*\d*\s*(?:mL|L|g|kg)\b)?)(?=[\s;:,()]|$)"
)
# What a unit's basis says after it, which is not the label of the next value.
QUALIFIER = re.compile(r"^(?:chất béo|béo)\s*/\s*(?:fat|lipid)\s*|^khối lượng mẫu khô\s*/\s*dry weight sample\s*", re.I)
# The words a limit names a detection limit with; such a limit lists sample types, each with its value after a colon.
DETECTION = re.compile(r"\b(?:e?LOD\d*|POD\d*%?)", re.I)
# The test portion a detection limit's unit may add, such as ", 25 mL" in "CFU/25g, 25 mL".
PORTION = re.compile(r"^[,\s]*\d+\s*mL\b")
BOUND_LABEL = re.compile(r"^(?:tới|đến)?\s*/?\s*to$", re.I)
EACH = re.compile(r"m[ỗo]i (?:chất|nguyên tố)\s*/?\s*|each (?:compound|element)", re.I)


@dataclass(frozen=True)
class LimitSegment:
    label_en: str
    label_vi: str
    kind: str  # LOQ, LOD, RANGE or BOUND
    value: float | None  # the limit of a LOQ or LOD; None for a range or a bound
    unit: str  # as the list writes it
    each: bool  # True when the list says it holds for each compound or element


def read_limit(text: str) -> list[LimitSegment]:
    """The segments of a limit, one per value. The text before a value, after the previous value's unit, is its label;
    a label that only names a bound sets the kind instead. A limit by detection limit gives its unit once, and its
    values are those after a colon or after the detection limit's name. A single value without a unit, such as a page
    number, is not a limit."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    detection = bool(DETECTION.search(text))
    segments, start, shared_unit = [], 0, ""
    for value in VALUE.finditer(text):
        if value.start() < start or (detection and not _after_label(text[: value.start()])):
            continue
        unit = UNIT.match(text, value.end())
        unit_text = unit.group(1) if unit and not EACH.match(text, unit.start(1)) else ""
        label = QUALIFIER.sub("", text[start : value.start()].strip())
        if segments and EACH.search(label):
            segments[-1] = _each(segments[-1])
            label = EACH.sub(" ", label)
        start = unit.end() if unit and unit_text else value.end()
        if detection:
            label, label_unit = _detection_label(label)
            shared_unit = unit_text or label_unit or shared_unit
            unit_text = unit_text or shared_unit
        segment = _segment(label, value, unit_text, detection)
        if segment:
            segments.append(segment)
    if segments and EACH.search(text[start:]):
        segments[-1] = _each(segments[-1])
    return segments


def _after_label(before: str) -> bool:
    before = before.rstrip()
    marker = None
    for marker in DETECTION.finditer(before):
        pass
    return before.endswith(":") or bool(marker and marker.end() == len(before))


def _detection_label(label: str) -> tuple[str, str]:
    """The sample type a detection limit's label names, and the unit it gives, such as "Nước sạch/domestic water" and
    "CFU/100 mL" for "eLOD50 CFU/100 mL: Nước sạch/domestic water"."""
    label = label.strip(" ;:")
    marker = DETECTION.search(label)
    if not marker:
        return label, ""
    head, tail = label[: marker.start()], label[marker.end() :].lstrip(" :")
    unit = UNIT.match(tail)
    rest = PORTION.sub("", tail[unit.end() :] if unit else tail)
    return (rest.strip(" ;:,") or head.strip(" ;:,")), (unit.group(1) if unit else "")


def _segment(label: str, value: re.Match, unit: str, detection: bool) -> LimitSegment | None:
    label = label.strip(" ;:")
    ranged = bool(value.group("low") or value.group("from"))
    if detection:
        kind = LOD
    elif BOUND_LABEL.match(label) or (value.group("sign") or "").strip() in ("≤", "<"):
        kind = BOUND
        label = "" if BOUND_LABEL.match(label) else label
    else:
        kind = RANGE if ranged else LOQ
    number = None if kind in (RANGE, BOUND) or ranged else _number(value.group("number"))
    unread = number is None and kind in (LOQ, LOD) and not ranged
    if unread or (number is not None and not unit):
        return None
    bilingual = BILINGUAL.match(label)
    label_vi, label_en = (bilingual.group(1), bilingual.group(2)) if bilingual else (label, label)
    return LimitSegment(label_en.strip(), label_vi.strip(), kind, number, unit, False)


def _each(segment: LimitSegment) -> LimitSegment:
    return LimitSegment(segment.label_en, segment.label_vi, segment.kind, segment.value, segment.unit, True)


# A comma is the decimal separator when the number has one, and its dots then separate thousands; None when it is no
# number, such as 1.000.5.
def _number(text: str) -> float | None:
    text = "".join(text.split())
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text.rstrip("."))
    except ValueError:
        return None


def unit_key(text: str | bool) -> str:
    """The unit folded for comparing: compatibility forms, case, spaces and the micro sign; oC and 0C are °C, and %wt is %."""
    text = text if isinstance(text, str) else ""
    key = "".join(unicodedata.normalize("NFKC", text).lower().split()).replace("μ", "u")
    if key in ("oc", "0c"):
        return "°c"
    if key in ("%wt", "%khốilượng"):
        return "%"
    return key
