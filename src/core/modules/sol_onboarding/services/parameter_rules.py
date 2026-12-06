"""Suggests the parameters a row of a list of accredited tests measures, from the words of its test name and limit."""

import re
from dataclasses import dataclass

# A phrase that opens a test name, then the words that only say a content is measured.
VERB_EN = re.compile(
    r"^(Determination of|Measurement of|Analysis of|Detection of|Enumeration of|Identification of"
    r"|Quantification of|Test methods? (?:of|for)|Methods? (?:of|for)|Tests? for)\b\s*(?:the\s+)?",
    re.I,
)
VERB_VI = re.compile(
    r"^(Xác định|Đo|Phát hiện|Định lượng nhanh|Định lượng|Phương pháp thử|Thử nghiệm|Thử)\b\s*", re.I
)
CONTENT_EN = re.compile(r"\bcontent\b", re.I)
CONTENT_VI = re.compile(r"\bhàm lượng\b", re.I)
# The technique a test name ends with, from its first word outside brackets to the end, such as "Petrifilm count plate
# method", "Colony count technique at 30 °C", "using Symphony agar", "Gravimetric method" or "Phương pháp lọc màng".
TECHNIQUE_EN = re.compile(
    r"\.?\s+(?![^()]*\))(?:by|using|in products with|Petrifilm|Compact Dry|Membrane filtration|Colony[ -]count"
    r"|Most probable number|count plate|[\w-]+\s+(?:method|technique))\b.*$",
    re.I,
)
TECHNIQUE_VI = re.compile(r"\.?\s+(?![^()]*\))(?:Phương pháp|Kỹ thuật|sử dụng)\b.*$", re.I)
# The condition a test name ends with outside brackets, such as "at Atmospheric Pressure" or "ở áp suất khí quyển".
CONDITION_EN = re.compile(r"\s+at\s+(?![^()]*\)).*$", re.I)
CONDITION_VI = re.compile(r"\s+(?:ở|tại)\s+(?![^()]*\)).*$", re.I)
# "and" / "và" between two names, but not inside brackets.
AND_EN = re.compile(r"\s+and\s+(?![^()]*\))", re.I)
AND_VI = re.compile(r"\s+và\s+(?![^()]*\))", re.I)
# A label of a limit and the value after it, such as "Zn: 15 mg/kg", "Benzen/benzene: 0,1 %wt" or "Aromatics: (5 ~ 99)
# % vol"; the value runs to its unit, so the next label starts after it.
LABEL_VALUE = re.compile(
    r"([^\W\d_][^:;]*?)\s*:\s*"
    r"(?:[≤≥<>]\s*)?(?:\([^)]*\)|[-+]?\d[\d.,]*)(?:\s*[~÷]\s*[\d.,]+\)?)?"
    r"\s*(?:%\s*(?:wt|vol)\b|[^\s;]+)?;?"
)
# A label in Vietnamese then English, split at the first slash after a word of two letters or more.
BILINGUAL = re.compile(r"^(.*?[^\W\d_]{2})\s*/\s*(.+)$")
# A limit by detection limit names its sample types, such as "eLOD50 CFU/100 mL: Nước sạch/domestic water: 1,4".
DETECTION = re.compile(r"\b(?:e?LOD|POD)", re.I)


@dataclass(frozen=True)
class ParameterName:
    name_en: str
    name_vi: str


@dataclass(frozen=True)
class Suggestion:
    parameters: list[ParameterName]
    note: str  # what the rules did, such as 'Dropped "Determination of"; split at "and"'


def suggest_parameters(test_vi: str, test_en: str, limit: str) -> list[ParameterName]:
    return suggest(test_vi, test_en, limit).parameters


def suggest(test_vi: str, test_en: str, limit: str) -> Suggestion:
    """The parameters of a row: the labels of its limit when it gives at least two, else the names the test name lists
    without its technique and condition, paired by position when both languages list as many. A name missing in one
    language is the other's. A limit by detection limit labels sample types, so its labels name no parameter."""
    labels = [] if DETECTION.search(limit) else [match.group(1) for match in LABEL_VALUE.finditer(limit)]
    if len(labels) > 1:
        names = [_label_names(label) for label in dict.fromkeys(labels)]
        return Suggestion(names, "Labels of the limit")
    verb = VERB_EN.match(test_en.strip()) or VERB_VI.match(test_vi.strip())
    vi = _stripped(test_vi, VERB_VI, CONTENT_VI, TECHNIQUE_VI, CONDITION_VI)
    en = _stripped(test_en, VERB_EN, CONTENT_EN, TECHNIQUE_EN, CONDITION_EN)
    parts_vi, parts_en = AND_VI.split(vi), AND_EN.split(en)
    if len(parts_vi) != len(parts_en):
        parts_vi, parts_en = [vi], [en]
    names = [
        ParameterName(_capitalised(name_en or name_vi), _capitalised(name_vi or name_en))
        for name_en, name_vi in zip(parts_en, parts_vi, strict=True)
        if name_en or name_vi
    ]
    note = []
    if verb:
        note.append(f'Dropped "{verb.group(1)}"')
    if len(names) > 1:
        note.append('split at "and"')
    return Suggestion(names, "; ".join(note))


def _label_names(label: str) -> ParameterName:
    bilingual = BILINGUAL.match(label)
    name_vi, name_en = (bilingual.group(1), bilingual.group(2)) if bilingual else (label, label)
    return ParameterName(_capitalised(name_en.strip()), _capitalised(name_vi.strip()))


def _stripped(name: str, *patterns: re.Pattern[str]) -> str:
    verb, content, technique, condition = patterns
    stripped = condition.sub("", technique.sub("", verb.sub("", name.strip())))
    return " ".join(content.sub(" ", stripped).split())


# Only a name that starts with an all lower case word of letters, so that pH, pKa, mRNA and p/m-xylene keep their case.
def _capitalised(name: str) -> str:
    first = name.split(" ", maxsplit=1)[0]
    return name[:1].upper() + name[1:] if first.isalpha() and first.islower() else name
