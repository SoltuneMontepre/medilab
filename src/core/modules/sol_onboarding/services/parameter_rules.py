"""Suggests the parameters a row of a list of accredited tests measures, from the words of its test name and limit."""

import re
from dataclasses import dataclass

# A phrase that opens a test name, then the words that only say a content is measured.
VERB_EN = re.compile(
    r"^(?:Determination of|Measurement of|Analysis of|Detection of|Enumeration of|Identification of"
    r"|Quantification of|Test for)\b\s*",
    re.I,
)
VERB_VI = re.compile(r"^(?:Xác định|Đo|Phát hiện|Định lượng|Thử nghiệm|Thử)\b\s*", re.I)
CONTENT_EN = re.compile(r"\bcontent\b", re.I)
CONTENT_VI = re.compile(r"\bhàm lượng\b", re.I)
# "and" / "và" between two names, but not inside brackets.
AND_EN = re.compile(r"\s+and\s+(?![^()]*\))", re.I)
AND_VI = re.compile(r"\s+và\s+(?![^()]*\))", re.I)
# A limit's segment that starts with the name of what it limits, such as "Aromatics: (5 ~ 99) % vol".
LABEL = re.compile(r"^\s*([^\W\d_][^:;]*?)\s*:\s*\S")


@dataclass(frozen=True)
class ParameterName:
    name_en: str
    name_vi: str


def suggest_parameters(test_vi: str, test_en: str, limit: str) -> list[ParameterName]:
    """The parameters of a row: the labels of its limit when at least two segments have one, else the names the test
    name lists, paired by position when both languages list as many. A name missing in one language is the other's."""
    labels = [label.group(1) for segment in limit.split(";") if (label := LABEL.match(segment))]
    if len(labels) > 1:
        return [ParameterName(label, label) for label in dict.fromkeys(labels)]
    vi, en = _stripped(test_vi, VERB_VI, CONTENT_VI), _stripped(test_en, VERB_EN, CONTENT_EN)
    parts_vi, parts_en = AND_VI.split(vi), AND_EN.split(en)
    if len(parts_vi) != len(parts_en):
        parts_vi, parts_en = [vi], [en]
    return [
        ParameterName(_capitalised(name_en or name_vi), _capitalised(name_vi or name_en))
        for name_en, name_vi in zip(parts_en, parts_vi, strict=True)
        if name_en or name_vi
    ]


def _stripped(name: str, verb: re.Pattern[str], content: re.Pattern[str]) -> str:
    return " ".join(content.sub(" ", verb.sub("", name.strip())).split())


# Only a name that starts with an all lower case word, so that pH, pKa and mRNA keep their case.
def _capitalised(name: str) -> str:
    return name[:1].upper() + name[1:] if name.split(" ", maxsplit=1)[0].islower() else name
