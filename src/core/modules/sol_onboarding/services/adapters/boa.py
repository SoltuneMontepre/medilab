import re
import unicodedata
from datetime import datetime
from itertools import pairwise, takewhile
from urllib.parse import urljoin, urlsplit

from odoo.addons.sol_onboarding.constants.onboarding import (
    KIND_CERTIFICATE,
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    KIND_TESTING_FIELD,
    KIND_TESTING_METHOD,
    SUGGESTED_RULES,
)
from odoo.addons.sol_onboarding.services.adapters.base import (
    Adapter,
    Fetched,
    OrganisationValues,
    Parsed,
    StagedValues,
)
from odoo.addons.sol_onboarding.services.adapters.registry import register
from odoo.addons.sol_onboarding.services.parameter_rules import Suggestion, suggest
from odoo.addons.sol_onboarding.services.parsing import ENGLISH_START, clean_text, html_tree, pdf_text
from odoo.addons.sol_onboarding.services.scope_table import ScopeRow, read_scope_rows

ISSUING_BODY = "BoA"
CODE_LABEL = "Mã số công nhận"
VALID_UNTIL_LABEL = "Ngày hiệu lực"
SCOPE_ID = "tochuc-congnhan"
ANNEX_TITLE = "LIST OF ACCREDITED TESTS"
PAGE_HEADER = "DANH MỤC PHÉP THỬ"
METHOD_CODE = re.compile(
    # Standard body, not right after "/" as in ISO/IEC; "Official Method" or "Method" after it is left out of the code.
    r"(?<!/)\b((?:BS|DIN|NF)\s+EN|EN\s+ISO|TCVN|ISO|ASTM|GOST|AOAC|SMEWW|EN|IEC|EPA|USP|BS|DIN|JIS|NF)\s+"
    r"(?:(?:Official\s+)?Method\s+)?"
    # Number, such as D 1500, 3113B, 9.054, 6579-1 or 4500-NO3-.E; a numeric part never stops inside a version.
    r"([A-Z]?\s?\d+[A-Z]?(?:[.\-]\d+(?![\da-z])|-[A-Z][A-Za-z\d]*[+\-]?|\.[A-Z](?![A-Za-z]))*)"
    r"(?:\s*([-:])\s*(\d{2,4}[a-z]*\d*))?"  # version, such as -12a, -21e1 or :2019
    r"(?:\s*\(\s*(e?\d{4})\s*\))?"  # reapproval year, such as (2019) or (e2003)
)
ROW = re.compile(r"^\s*(\d{1,3})\.(?=\s|$)", re.M)
FIELD = re.compile(r"Lĩnh vực thử nghiệm\s*:\s*(\S.*)\n\s*Field of testing\s*:\s*(\S.*)")
CERTIFICATE_CODE = re.compile(r"Code\s*:\s*([A-Z][A-Z ]*\d+)")
VALID_UNTIL = re.compile(r"đến ngày\s+(\d{2}/\d{2}/\d{4})")
# A word that starts with a number, such as a limit of quantitation, ends a method's title.
TITLE_END = re.compile(r"\(?\d")


# Reads the organisation search of the Bureau of Accreditation, an organisation's page and its accreditation scope.
@register("boa")
class BoaAdapter(Adapter):
    def organisation_list_pages(self):
        return [self.source.start_url]

    def organisation_pages(self, organisation):
        return [organisation.url]

    def parse(self, document: Fetched, sector: str | None) -> Parsed:
        if document.content_type == "pdf":
            return Parsed(self._annex(document.body))
        tree = html_tree(document.body)
        if urlsplit(document.url).path == urlsplit(self.source.start_url).path:
            return self._organisation_list(tree, document.url)
        return self._organisation_page(tree, document.url)

    def uploaded_scope(self, body: bytes) -> tuple[StagedValues, ...]:
        """What an uploaded list of accredited tests stages, as a fetched one does, and its certificate. The
        certificate is staged only when the file gives its code and its end of validity, with the values the
        organisation's page gives, so the same certificate is staged once."""
        text = unicodedata.normalize("NFC", pdf_text(body))
        records = self._annex(body)
        code, until = CERTIFICATE_CODE.search(text), VALID_UNTIL.search(text)
        valid_until = _iso_date(until.group(1)) if until else ""
        if not (records and code and valid_until):
            return records
        values = {
            "code": clean_text(code.group(1)),
            "issuing_body": ISSUING_BODY,
            "valid_from": "",
            "valid_until": valid_until,
        }
        return (StagedValues(KIND_CERTIFICATE, values["code"], values, "en_US"), *records)

    def _organisation_list(self, tree, url: str) -> Parsed:
        organisations = []
        for row in tree.find_class("views-row"):
            link = next(row.iter("a"), None)
            name, unit = _text(row, "tochuc-ten"), _text(row, "tochuc-dvcq")
            if link is None or not link.get("href") or not name:
                continue
            address = urljoin(url, link.get("href"))
            organisations.append(
                OrganisationValues(
                    key=urlsplit(address).path.rstrip("/").rpartition("/")[2],
                    name=f"{name} ({unit})" if unit and unit != name else name,
                    url=address,
                    accreditation_code=_text(row, "stt-item") or None,
                )
            )
        links = tuple(urljoin(url, a.get("href")) for a in tree.iter("a") if a.get("rel") == "next" and a.get("href"))
        return Parsed(organisations=tuple(organisations), links=links)

    def _organisation_page(self, tree, url: str) -> Parsed:
        labels = {}
        for label in tree.find_class("label-maso"):
            value = label.getnext()
            labels[clean_text(label.text_content())] = "" if value is None else clean_text(value.text_content())
        code = labels.get(CODE_LABEL)
        if not code:
            return Parsed()
        values = {
            "code": code,
            "issuing_body": ISSUING_BODY,
            "valid_from": "",
            "valid_until": _iso_date(labels.get(VALID_UNTIL_LABEL, "")),
        }
        scope = tree.get_element_by_id(SCOPE_ID, None)
        # A scope PDF is a link, or an embedded viewer that holds the PDF's address in data-src.
        elements = [] if scope is None else scope.iter("a", "iframe")
        hrefs = [urljoin(url, e.get("href" if e.tag == "a" else "data-src", "")) for e in elements]
        links = tuple(dict.fromkeys(href for href in hrefs if urlsplit(href).path.lower().endswith(".pdf")))
        # In English, since Laboratory's import writes the names of the scope's methods in the certificate's language.
        return Parsed((StagedValues(KIND_CERTIFICATE, code, values, "en_US"),), links=links)

    def _annex(self, body: bytes) -> tuple[StagedValues, ...]:
        """What a list of accredited tests stages: read as a table when it has drawn cell borders, else as text.
        Nothing for any other PDF."""
        text = unicodedata.normalize("NFC", pdf_text(body))
        if ANNEX_TITLE not in text:
            return ()
        rows = read_scope_rows(body)
        return self._annex_rows(text, rows) if rows else self._annex_text(text)

    def _annex_rows(self, text: str, rows: list[ScopeRow]) -> tuple[StagedValues, ...]:
        """The testing fields, methods, sample types, suggested parameters and scope lines of the rows of a list, in
        that order. A row stages one scope line per method code, keyed without the row number, so a list that renumbers
        stages nothing again, and each line names the parameters the rules suggest for its row."""
        certificate_code = _certificate_code(text)
        parent = (KIND_CERTIFICATE, certificate_code) if certificate_code else None
        testing_fields, methods, sample_types, parameters, lines = {}, {}, {}, {}, {}
        for row in rows:
            if row.field_vi:
                values = {"code": "", "name": row.field_en}
                testing_fields.setdefault(row.field_vi, StagedValues(KIND_TESTING_FIELD, row.field_vi, values, "en_US"))
            sample_type_key = row.material_en.lower()
            if sample_type_key:
                values = {"name": row.material_en, "name_vi": row.material_vi}
                sample_types.setdefault(
                    sample_type_key, StagedValues(KIND_SAMPLE_TYPE, sample_type_key, values, "en_US")
                )
            suggestion = suggest(row.test_vi, row.test_en, row.limit)
            suggested = _suggested_parameters(suggestion)
            for match in METHOD_CODE.finditer(row.methods):
                code = _code(match)
                method_key = f"{certificate_code}: {code}" if certificate_code else code
                values = {"code": code, "name": row.test_en or code, "field_key": row.field_vi}
                methods.setdefault(code, StagedValues(KIND_TESTING_METHOD, method_key, values, "en_US", parent=parent))
                key = f"{method_key}: {row.material_en}: {row.test_en}"
                values = {
                    "method_key": method_key,
                    "sample_type_key": sample_type_key,
                    "test_vi": row.test_vi,
                    "test_name": row.test_en,
                    "limit": row.limit,
                }
                links = tuple((KIND_TEST_PARAMETER, parameter_key) for parameter_key in suggested)
                line = StagedValues(
                    KIND_SCOPE_LINE,
                    key,
                    values,
                    "en_US",
                    parent=parent,
                    links=links,
                    suggested_by=SUGGESTED_RULES if links else None,
                    note=suggestion.note or None,
                )
                lines.setdefault(key, line)
                for parameter_key, parameter in suggested.items():
                    parameters.setdefault(parameter_key, parameter)
        return (
            *testing_fields.values(),
            *methods.values(),
            *sample_types.values(),
            *parameters.values(),
            *lines.values(),
        )

    def _annex_text(self, text: str) -> tuple[StagedValues, ...]:
        """The testing fields and methods of a list of accredited tests read as text, fields first; nothing for any
        other text."""
        text = unicodedata.normalize("NFC", text)
        if ANNEX_TITLE not in text:
            return ()
        certificate_code = _certificate_code(text)
        parent = (KIND_CERTIFICATE, certificate_code) if certificate_code else None
        headers = [
            (match.start(), clean_text(match.group(1)), clean_text(match.group(2))) for match in FIELD.finditer(text)
        ]
        testing_fields = {}
        for _start, key, name in headers:
            testing_fields.setdefault(key, StagedValues(KIND_TESTING_FIELD, key, {"code": "", "name": name}, "en_US"))
        methods = {}
        bounds = [match.start() for match in ROW.finditer(text)] + [len(text)]
        for start, end in pairwise(bounds):
            segment = text[start:end]
            field_key = next((key for at, key, _name in reversed(headers) if at < start), "")
            title = _title(segment)
            for match in METHOD_CODE.finditer(segment):
                code = _code(match)
                key = f"{certificate_code}: {code}" if certificate_code else code
                values = {"code": code, "name": title or code, "field_key": field_key}
                methods.setdefault(code, StagedValues(KIND_TESTING_METHOD, key, values, "en_US", parent=parent))
        return (*testing_fields.values(), *methods.values())


def _text(row, class_name: str) -> str:
    return clean_text(" ".join(element.text_content() for element in row.find_class(class_name)))


# The parameters the rules suggest for a row, by key.
def _suggested_parameters(suggestion: Suggestion) -> dict[str, StagedValues]:
    return {
        name.name_en.lower(): StagedValues(
            KIND_TEST_PARAMETER,
            name.name_en.lower(),
            {"name": name.name_en, "name_vi": name.name_vi},
            "en_US",
            suggested_by=SUGGESTED_RULES,
        )
        for name in suggestion.parameters
    }


def _certificate_code(text: str) -> str:
    certificate = CERTIFICATE_CODE.search(text)
    return clean_text(certificate.group(1)) if certificate else ""


def _iso_date(value: str) -> str:
    try:
        return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return ""


def _code(match: re.Match) -> str:
    body, number, separator, version, year = match.groups()
    code = f"{' '.join(body.split())} {''.join(number.split())}"
    if version:
        code += f"{separator}{version}"
    if year:
        code += f" ({year})"
    return code


# The English test name of a row, from its first English word to the first word that is not English text. The header
# of the next page and the label of a limit of quantitation are not part of it.
def _title(segment: str) -> str:
    text = clean_text(METHOD_CODE.sub(" ", segment.partition(PAGE_HEADER)[0]))
    start = ENGLISH_START.search(text)
    if not start:
        return ""
    words = text[start.start() :].split()
    title = list(takewhile(lambda word: word.isascii() and not TITLE_END.match(word), words))
    # A word ending in a colon right before a limit is its label, after the Vietnamese half that ends in a slash.
    if title and title[-1].endswith(":"):
        title.pop()
        while title and title[-1].endswith("/"):
            title.pop()
    return " ".join(title)
