"""The sentences the system writes to confirm a change, so the person reads what MediLab holds, not what the model
wrote: a translated template whose named places are filled with the records' codes or names, which the panel shows as
chips, and with plain values."""

from collections.abc import Mapping

from odoo.models import BaseModel

from odoo.addons.sol_assistant.services.records import chips


def place(env, value, shown):
    """What fills one named place: the codes or names of the records the person may read, each added to the chips
    shown, else the value as text. A record the person may not read is named by its type only."""
    if not isinstance(value, BaseModel):
        return "" if value is None else str(value)
    labels = []
    for record in value:
        found = chips(env, [record])
        if not found:
            labels.append(record._description)
            continue
        chip = found[0]
        if not any(own["model"] == chip["model"] and own["id"] == chip["id"] for own in shown):
            shown.append(chip)
        labels.append(chip["code"] or chip["name"])
    return ", ".join(labels)


def sentence(env, template, records):
    """A system-written confirmation: the template translated into the person's language, its named places filled,
    and the chips of the records it names. The template is a lazy translation with places in braces; records maps
    each place to a recordset or a value, such as a deadline already written with services.confirmations.spoken_time.

    Example: sentence(env, _lt("Task {task} was created for {person}, due {deadline}."), {"task": task, "person":
    employee, "deadline": "tomorrow at 10:00"}) is {"text": "Task TK-2026-0012 was created for Nguyễn Văn An, due
    tomorrow at 10:00.", "records": [chip of the task, chip of the employee]}."""
    shown = []
    values = {name: place(env, value, shown) for name, value in records.items()}
    return {"text": env._(template).format(**values), "records": shown}


def missing(operations):
    """The names of the operations that change something and declare no confirmation, sorted. operations is the
    registry's mapping or any list of its operations.

    Example: missing(declared_operations()) is [] when every changing operation declares its confirmation."""
    listed = operations.values() if isinstance(operations, Mapping) else operations
    return sorted(operation.name for operation in listed if operation.changes and operation.confirmation is None)
