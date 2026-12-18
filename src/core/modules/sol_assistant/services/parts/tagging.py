"""The records a person tags in a message with @: the document types of the declared table that have a read of one
record, and the types other operations read, with people found by name as the lookup finds them. Everything is
searched as the person, so a record they may not read is never offered."""

import re

from odoo.fields import Domain

from odoo.addons.sol_assistant.constants.lookup import SUGGEST_SCORE
from odoo.addons.sol_assistant.services.document_reads import available, readable, searchable_code, text_domain
from odoo.addons.sol_assistant.services.lookup import code_key, scored
from odoo.addons.sol_assistant.services.read_specs import DOCUMENT_TYPES, READ, DocumentType
from odoo.addons.sol_assistant.services.records import chip
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

# The types other operation files read one record of, as the table would declare them for a search: their word, model,
# module and the fields a text finds them by besides name and code.
READ_ELSEWHERE = (
    DocumentType("task", "medilab.task", "", "", (), ()),
    DocumentType(
        "sample_test", "medilab.sample.test", "", "", (), (), searched=("sample_id.code", "parameter_id.name")
    ),
    DocumentType("machine", "medilab.machine", "", "", (), ()),
    DocumentType("payment", "medilab.payment.request", "", "", (), (), module="sol_commerce"),
    DocumentType("order", "sale.order", "", "", (), (), module="sol_commerce"),
    DocumentType("plan_revision", "medilab.plan.revision", "", "", (), ()),
    DocumentType("priority_review", "medilab.priority.review", "", "", (), ()),
    DocumentType("onboarding_run", "medilab.onboarding.run", "", "", (), (), module="sol_onboarding"),
    DocumentType(
        "onboarding_staged_record", "medilab.onboarding.staged.record", "", "", (), (), module="sol_onboarding"
    ),
)
# The parts of a typed code compared with stored codes, such as PTN, 26, 11 and 0042 of PTN.26.11.0042.
CODE_PARTS = re.compile(r"[A-Za-z0-9]+")


def _types():
    return [*(spec for spec in DOCUMENT_TYPES if READ in spec.operations), *READ_ELSEWHERE]


def _label(env, model):
    # sudo: the name of the document type, which every internal user sees on the screen.
    return env["ir.model"].sudo()._get(model).name or env[model]._description


def _referenceable_types(env):
    """The types of the table and of the other reads the person may tag, each once."""
    seen, found = set(), []
    for spec in _types():
        if spec.model in seen or not available(spec)(env):
            continue
        seen.add(spec.model)
        found.append(spec)
    return found


def referenceable(env):
    """The document types the person may tag: those of installed modules, not left out, that they may read.

    Example: [{"model": "medilab.test.parameter", "type": "test_parameter", "label": "Test Parameter"}, ...]
    """
    return [
        {"model": spec.model, "type": spec.name, "label": _label(env, spec.model)} for spec in _referenceable_types(env)
    ]


def _same_code(env, model, query, limit):
    """The records whose code is the query once case and separators are folded, as the person reads them."""
    code = env[model]._fields.get("code")
    parts = CODE_PARTS.findall(query)
    if not searchable_code(code) or not parts or not any(char.isdigit() for char in query):
        return env[model].browse()
    candidates = env[model].search([("code", "ilike", part) for part in parts], limit=limit * 4)
    key = code_key(query)
    return candidates.filtered(lambda record: code_key(record.code) == key)[:limit]


def _people(env, query, limit):
    """People by name or code, closest first, as the lookup scores them."""
    ids = [record.id for value, record in scored(env, MODEL_PERSON, query) if value >= SUGGEST_SCORE]
    return env[MODEL_PERSON].browse(ids[:limit])


def search(env, query, limit=8):
    """The chips of the records a text typed after @ names: per type, the records whose code is the text first, then
    those whose name, code or searched fields have it; at most limit per type, people by name as the lookup finds them.

    Example: search(env, "ptn.26.11.0042") -> [{"model": "medilab.sample", "id": 42, "type": "Sample",
    "code": "PTN.26.11.0042", "name": "...", "status": "Received", "status_tone": "info", "detail": "Drinking water"}]
    """
    query = (query or "").strip()
    if not query:
        return []
    exact, named = [], []
    for spec in _referenceable_types(env):
        if spec.model == MODEL_PERSON:
            named.extend(readable(_people(env, query, limit)))
            continue
        same = readable(_same_code(env, spec.model, query, limit))
        exact.extend(same)
        if len(same) < limit:
            others = env[spec.model].search(
                text_domain(env, spec, query) & Domain("id", "not in", same.ids), limit=limit - len(same)
            )
            named.extend(readable(others))
    return [chip(record) for record in [*exact, *named]]


def reference(env, model, record_id):
    """One record as a chip, when its type is referenceable and the person may read it; else None.

    Example: reference(env, "medilab.test.parameter", 7) -> {"model": "medilab.test.parameter", "id": 7, ...}
    """
    if not isinstance(record_id, int) or isinstance(record_id, bool) or record_id < 1:
        return None
    if model not in {spec.model for spec in _referenceable_types(env)}:
        return None
    record = readable(env[model].with_context(active_test=False).search([("id", "=", record_id)], limit=1))
    return chip(record) if record else None
