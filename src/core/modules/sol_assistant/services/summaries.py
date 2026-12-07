"""The change an action would make, as the panel shows it before the person decides."""

SUMMARY_FIELDS = "fields"


def change(field, before, after):
    """One changed value, as text."""
    return {"field": field, "before": before or "", "after": after or ""}


def fields_summary(record, changes):
    """The values a change sets on a record, or on a new record when `record` is empty, each with its value before."""
    document = {"model": record._name, "id": record.id, "name": record.display_name} if record else None
    return {"kind": SUMMARY_FIELDS, "document": document, "changes": [item for item in changes if item]}


def selection_label(record, field_name, value):
    """The label of a value of a selection field, in the person's language."""
    return dict(record._fields[field_name]._description_selection(record.env)).get(value, value or "")
