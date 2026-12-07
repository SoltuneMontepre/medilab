"""The change an action would make, as the panel shows it before the person decides."""

from odoo.addons.sol_assistant.services.parts.chips import chip_name

SUMMARY_FIELDS = "fields"
LINE_ADDED = "added"
LINE_CHANGED = "changed"
LINE_REMOVED = "removed"


def change(field, before, after):
    """One changed value, as text."""
    return {"field": field, "before": before or "", "after": after or ""}


def line(state, label, changes):
    """One line of the document, such as an order's, that the change adds, changes or removes, with its values."""
    return {"state": state, "label": label, "changes": [item for item in changes if item]}


def warning(text, acknowledge=False):
    """What the person reads before the step; one to acknowledge keeps the step from being done until they tick it."""
    return {"text": text, "acknowledge": acknowledge}


def fields_summary(record, changes, lines=(), warnings=()):
    """The values a change sets on a record, or on a new record when `record` is empty, each with its value before,
    with the lines it adds, changes or removes and the warnings to read first. The record is named as its chip names
    it, so a payment is its amount, customer and day, never its draft name."""
    document = {"model": record._name, "id": record.id, "name": chip_name(record.env, record)} if record else None
    summary = {"kind": SUMMARY_FIELDS, "document": document, "changes": [item for item in changes if item]}
    if lines:
        summary["lines"] = list(lines)
    if warnings:
        summary["warnings"] = list(warnings)
    return summary


def selection_label(record, field_name, value):
    """The label of a value of a selection field, in the person's language."""
    return dict(record._fields[field_name]._description_selection(record.env)).get(value, value or "")
