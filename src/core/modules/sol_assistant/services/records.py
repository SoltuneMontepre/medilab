"""Records as the panel shows them: a chip with the record's type, its code or name and its status, which opens the
record. The model never formats a record; the panel turns the codes and names of the chips the answers gave into chips
in the text."""

from odoo.addons.sol_assistant.constants.records import (
    DEFAULT_ICON,
    NAMED_BY_NAME,
    RECORD_ICONS,
    RECORDS_PER_ANSWER,
    STATUS_FIELDS,
)
from odoo.addons.sol_assistant.services.parts.chips import chip_code, chip_name, detail, status_tone
from odoo.addons.sol_assistant.services.parts.facts import record_facts
from odoo.addons.sol_assistant.services.summaries import selection_label


def chip(record):
    """One record as a chip, in the person's language: its status with the tone its list colours it in, and the fact
    that tells it from another of its kind, as the record's environment may read it."""
    status = next(
        (name for name in STATUS_FIELDS if name in record._fields and record._fields[name].type == "selection"), None
    )
    return {
        "model": record._name,
        "id": record.id,
        # sudo: the name of the document type, which every internal user sees on the screen.
        "type": record.env["ir.model"].sudo()._get(record._name).name or record._description,
        "icon": RECORD_ICONS.get(record._name, DEFAULT_ICON),
        "code": "" if record._name in NAMED_BY_NAME else chip_code(record),
        "name": chip_name(record.env, record),
        "status": selection_label(record, status, record[status]) if status else "",
        "status_tone": status_tone(record),
        "detail": detail(record.env, record),
    }


def records_in(env, value):
    """The records an answer's data names as an object with a model and an id, such as the document a task opens."""
    found = {}

    def walk(item):
        if isinstance(item, dict):
            model, record_id = item.get("model"), item.get("id")
            if isinstance(model, str) and isinstance(record_id, int) and model in env:
                found.setdefault(model, []).append(record_id)
            for child in item.values():
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)

    walk(value)
    return [env[model].browse(ids) for model, ids in found.items()]


def chips(env, recordsets, facts=False):
    """The chips of the records, each once and at most RECORDS_PER_ANSWER; a record the environment may not read is
    left out. With `facts`, as an answer's list shows them, each has the facts and the flag of its type."""
    shown, seen = [], set()
    for records in recordsets:
        for record in records.with_env(env).exists()._filtered_access("read"):
            if (record._name, record.id) in seen:
                continue
            seen.add((record._name, record.id))
            shown.append({**chip(record), **(record_facts(env, record) if facts else {})})
            if len(shown) == RECORDS_PER_ANSWER:
                return shown
    return shown


def listed(env, model, rows):
    """The records of an answer's rows, each a dict with the record's id."""
    return env[model].browse([row["id"] for row in rows or ()])


def documents_of(recordsets):
    """The records an action created or changed, as model and id pairs, as the action keeps them."""
    return [{"model": record._name, "id": record.id} for records in recordsets for record in records]


def kept_records(env, documents):
    """The records of an action's kept documents."""
    return [env[document["model"]].browse(document["id"]) for document in documents or () if document["model"] in env]
