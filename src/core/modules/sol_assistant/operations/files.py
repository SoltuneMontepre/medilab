"""The assistant's read of the text of a file a record holds: a certificate's, a quality registration's or a
regulation's document, a subcontractor's report on a dispatch, or an onboarding run's scope file. The file is read
through its attachment as the person, so one they may not open is not read; only PDF and plain-text files are read,
and only while pdfminer can be imported."""

import importlib.util
from io import BytesIO

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services.document_reads import find_any
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_QUALITY_REGISTRATION,
    MODEL_REGULATION,
    MODEL_SUBCONTRACT_DISPATCH,
)

_lt = LazyTranslate(__name__)

# The files a record holds, by the kind of record: its model, its file field and the field of the file's name.
FILES = {
    "accreditation_certificate": (MODEL_ACCREDITATION_CERTIFICATE, "document_file", "document_filename"),
    "quality_registration": (MODEL_QUALITY_REGISTRATION, "document_file", "document_filename"),
    "regulation": (MODEL_REGULATION, "document_file", "document_filename"),
    "subcontract_dispatch": (MODEL_SUBCONTRACT_DISPATCH, "report_file", "report_filename"),
    "onboarding_run": ("medilab.onboarding.run", "scope_file", "scope_filename"),
}
# The pages of a PDF and the characters of a file an answer gives at most.
PAGE_LIMIT = 20
CHARACTER_LIMIT = 30000
PDF = "application/pdf"


def reads_pdf(env):
    return importlib.util.find_spec("pdfminer") is not None


def pdf_pages(body):
    """The text of each page of a PDF, one page more than the limit at most, so a longer file is known to be cut."""
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LTTextContainer

    return [
        "".join(element.get_text() for element in page if isinstance(element, LTTextContainer))
        for page in extract_pages(BytesIO(body), maxpages=PAGE_LIMIT + 1)
    ]


def attachment_of(env, kind, record_id):
    """The record's file as the person reaches it, with the record and the file's name."""
    model, field, name_field = FILES[kind]
    if model not in env:
        raise OperationRefused(env._("Files of this kind are not in this database."))
    record = find_any(env, model, record_id)
    if not record._has_field_access(record._fields[field], "read"):
        raise OperationRefused(env._("You may not open this file."))
    attachment = env["ir.attachment"].search(
        [("res_model", "=", model), ("res_field", "=", field), ("res_id", "=", record.id)], limit=1
    )
    if not attachment:
        raise OperationRefused(env._("%s holds no file.", record.display_name))
    return record, attachment, record[name_field] or attachment.name


def text_of(env, attachment):
    """The file's text, capped, with notes on what was left out or could not be read."""
    notes = []
    mimetype = attachment.mimetype or ""
    if mimetype == PDF:
        try:
            pages = pdf_pages(attachment.raw)
        except Exception:  # an uploaded PDF is untrusted: any reader failure means it cannot be read
            raise OperationRefused(env._("The PDF could not be read; it may be damaged or protected.")) from None
        if len(pages) > PAGE_LIMIT:
            pages = pages[:PAGE_LIMIT]
            notes.append(env._("Only the first %s pages were read.", PAGE_LIMIT))
        text = "\n\f".join(pages)
        if pages and not text.strip():
            notes.append(env._("The file is a scan without text, so its content cannot be read."))
    elif mimetype.startswith("text/"):
        text = attachment.raw.decode("utf-8", errors="replace")
    else:
        raise OperationRefused(env._("Only PDF and plain-text files can be read; this one is %s.", mimetype))
    if len(text) > CHARACTER_LIMIT:
        text = text[:CHARACTER_LIMIT]
        notes.append(env._("The text was cut after %s characters.", CHARACTER_LIMIT))
    return text.strip(), notes


@assistant_operation(
    "file.read",
    "The text of the file a record holds, by the kind of record and its id: an accreditation certificate's, a quality "
    "registration's or a regulation's document, a subcontractor's report on a dispatch, or an onboarding run's scope "
    f"file. Only PDF and plain-text files; at most {PAGE_LIMIT} pages and {CHARACTER_LIMIT} characters, with a note "
    "when the text was cut or the file is a scan without text.",
    {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(FILES), "description": "The kind of record that holds the file"},
            "record_id": {"type": "integer", "description": "The record's id"},
        },
        "required": ["kind", "record_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY_ALWAYS,
    label=_lt("Reading a file"),
    done_label=_lt("Read a file"),
    available=reads_pdf,
    records=lambda env, arguments, data: [env[FILES[arguments["kind"]][0]].browse(data["id"])],
)
def read_file(env, arguments):
    record, attachment, name = attachment_of(env, arguments["kind"], arguments["record_id"])
    text, notes = text_of(env, attachment)
    return {"id": record.id, "record": record.display_name, "file": name, "text": text, "notes": notes}
