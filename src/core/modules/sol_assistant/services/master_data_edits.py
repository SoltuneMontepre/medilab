"""How the assistant changes master data: a kind of record declares the fields a change may set, and gets a create,
an update, an archive and unarchive, and a remove where it is a link people take away, each made by the same create,
write and Archive and Unarchive actions as its form, so the form's checks and the person's permissions apply. Each
change is confirmed by the person first, with every field before and after and both ends of a link."""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.fields import Command
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM
from odoo.addons.sol_assistant.services.document_reads import find_any, row
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, installed
from odoo.addons.sol_assistant.services.read_specs import LABORATORY, MASTER_DATA, laboratory_work
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label

_lt = LazyTranslate(__name__)

# The kinds of value a change sets; a selection is given as the tuple of its values.
TEXT = "text"
NUMBER = "number"
WHOLE = "whole"
FLAG = "flag"
DAY = "day"
TIME = "time"
RECORD = "record"
RECORDS = "records"


@dataclass(frozen=True)
class Editable:
    """A kind of master data the assistant changes: the fields a change may set, each with its kind of value, those a
    new one needs, the fields that are the ends of a link, and which of its changes it is given."""

    # Prefix of the operations' names, the same as the type's list and read.
    name: str
    model: str
    # The kind of record in a sentence, such as "a test parameter".
    title: str
    # Field name to its kind of value.
    values: dict
    required: tuple = ()
    ends: tuple = ()
    create: bool = True
    update: bool = True
    archive: bool = False
    remove: bool = False
    # Whether only a person with Laboratory work may change it, such as machines.
    laboratory: bool = False
    # The module the model belongs to, and the guide category of its operations.
    module: str = LABORATORY
    category: str = MASTER_DATA


def may(editable, action):
    """Whether the person may take the action on the kind of record, by its access and the permission mixin."""

    present = installed(editable.module) if editable.module != LABORATORY else None

    def check(env):
        if present and not present(env):
            return False
        if editable.model not in env or (editable.laboratory and not laboratory_work(env)):
            return False
        model = env[editable.model]
        if action == "archive":
            return model.has_access("write") and model._has_permission("archive")
        return model.has_access(action)

    return check


def words(name):
    """The field's name in words, such as "main group" for main_group_id."""
    return name.removesuffix("_ids").removesuffix("_id").replace("_", " ")


def property_of(name, kind):
    if isinstance(kind, tuple):
        return {"type": "string", "enum": list(kind), "description": f"The {words(name)}"}
    schemas = {
        TEXT: {"type": "string", "description": f"The {words(name)}"},
        NUMBER: {"type": "number", "description": f"The {words(name)}"},
        WHOLE: {"type": "integer", "description": f"The {words(name)}"},
        FLAG: {"type": "boolean", "description": f"The {words(name)}"},
        DAY: {"type": "string", "description": f"The {words(name)}, a date YYYY-MM-DD"},
        TIME: {"type": "string", "description": f"The {words(name)}, YYYY-MM-DD HH:MM in the person's time zone"},
        RECORD: {"type": "integer", "description": f"The id of the {words(name)}"},
        RECORDS: {
            "type": "array",
            "items": {"type": "integer", "minimum": 1},
            "description": f"The ids of the {words(name)}, replacing those it has",
        },
    }
    return schemas[kind]


def values_schema(editable, with_id):
    properties = {name: property_of(name, kind) for name, kind in editable.values.items()}
    required = list(editable.required)
    if with_id:
        properties = {"record_id": {"type": "integer", "description": "The record's id"}, **properties}
        required = ["record_id"]
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def id_schema():
    return {
        "type": "object",
        "properties": {"record_id": {"type": "integer", "description": "The record's id"}},
        "required": ["record_id"],
        "additionalProperties": False,
    }


def local_time(env, text):
    """A time the person gave in their time zone, as the naive UTC MediLab keeps."""
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    try:
        moment = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        raise OperationRefused(env._("Give a time as YYYY-MM-DD HH:MM; %s is not one.", text)) from None
    return moment.replace(tzinfo=zone).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def day(env, text):
    try:
        return fields.Date.to_date(text.strip())
    except ValueError:
        raise OperationRefused(env._("Give a date as YYYY-MM-DD; %s is not one.", text)) from None


def converted(env, editable, arguments):
    """The values to write, each checked: a record among those the person may read, a date or time, a number. Returns
    the values and the records or texts each stands for, to show in the summary."""
    model = env[editable.model]
    values, shown = {}, {}
    for name, value in arguments.items():
        if name == "record_id":
            continue
        kind = editable.values[name]
        if kind == TIME:
            values[name] = local_time(env, value)
            shown[name] = value
        elif kind == DAY:
            values[name] = day(env, value)
            shown[name] = values[name].isoformat()
        elif kind == NUMBER:
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise OperationRefused(env._("The argument %s must be a number.", name))
            values[name] = shown[name] = value
        elif kind == RECORDS:
            ids = [item for item in value if isinstance(item, int) and not isinstance(item, bool) and item > 0]
            if len(ids) != len(value) or len(ids) > LIST_LIMIT:
                raise OperationRefused(env._("Give the records of %s by their ids.", name))
            found = env[model._fields[name].comodel_name].search([("id", "in", ids)])
            if len(found) != len(set(ids)):
                raise OperationRefused(env._("Some records of %s were not found among those you may read.", name))
            values[name] = [Command.set(found.ids)]
            shown[name] = found
        elif kind == RECORD:
            found = find_any(env, model._fields[name].comodel_name, value)
            values[name] = found.id
            shown[name] = found
        else:
            values[name] = shown[name] = value
    return values, shown


def as_text(env, record_model, name, value):
    """A value as the summary shows it."""
    field = record_model._fields[name]
    if field.type in ("many2one", "many2many"):
        return ", ".join(value.mapped("display_name"))
    if field.type == "selection":
        return selection_label(record_model, name, value)
    if field.type == "boolean":
        return env._("Yes") if value else env._("No")
    if field.type == "datetime" and value:
        return (
            value
            if isinstance(value, str)
            else fields.Datetime.context_timestamp(record_model, value).strftime("%Y-%m-%d %H:%M")
        )
    if field.type == "date" and value:
        return value.isoformat() if not isinstance(value, str) else value
    return "" if value is False or value is None else str(value)


def label_of(env, model, name):
    return env[model]._fields[name]._description_string(env)


def answer(env, editable, record):
    """The record as its read gives it after the change, with the fields a change may set."""
    names = [name for name in editable.values if name in record._fields]
    return row(record, [*names, "active"] if editable.archive else names, True)


def records_of(editable):
    """The record a change answers, with the records at the ends of its link."""

    def records(env, arguments, data):
        record = env[editable.model].browse(data["id"])
        return [record, *(record[end] for end in editable.ends)]

    return records


def declare(editable):
    """Register the changes the kind is given."""
    if editable.create:
        declare_create(editable)
    if editable.update:
        declare_update(editable)
    if editable.archive:
        declare_archive(editable, True)
        declare_archive(editable, False)
    if editable.remove:
        declare_remove(editable)


def declare_create(editable):
    model = editable.model

    def create_summary(env, arguments):
        _values, shown = converted(env, editable, arguments)
        return fields_summary(
            env[model].browse(),
            [
                change(label_of(env, model, name), "", as_text(env, env[model], name, value))
                for name, value in shown.items()
            ],
        )

    @assistant_operation(
        f"{editable.name}.create",
        f"Create {editable.title}, as its form does, with the values given; the others take their defaults.",
        values_schema(editable, False),
        TIER_CONFIRM,
        category=editable.category,
        summary=create_summary,
        label=_lt("Creating master data"),
        done_label=_lt("Created master data"),
        available=may(editable, "create"),
        records=records_of(editable),
        confirmation=lambda env, arguments, data: env._("%s was created.", data["name"]),
    )
    def create_record(env, arguments):
        values, _shown = converted(env, editable, arguments)
        return answer(env, editable, env[model].create(values))


def declare_update(editable):
    model = editable.model

    def update_summary(env, arguments):
        record = find_any(env, model, arguments["record_id"])
        _values, shown = converted(env, editable, arguments)
        if not shown:
            raise OperationRefused(env._("Give at least one value to change."))
        changes = [
            change(label_of(env, model, end), record[end].display_name, record[end].display_name)
            for end in editable.ends
            if end not in shown
        ]
        changes += [
            change(
                label_of(env, model, name),
                as_text(env, record, name, record[name]),
                as_text(env, record, name, value),
            )
            for name, value in shown.items()
        ]
        return fields_summary(record, changes)

    @assistant_operation(
        f"{editable.name}.update",
        f"Change {editable.title} by its id, as its form does: only the values given change.",
        values_schema(editable, True),
        TIER_CONFIRM,
        category=editable.category,
        summary=update_summary,
        label=_lt("Changing master data"),
        done_label=_lt("Changed master data"),
        available=may(editable, "write"),
        records=records_of(editable),
        confirmation=lambda env, arguments, data: env._("%s was changed.", data["name"]),
    )
    def update_record(env, arguments):
        record = find_any(env, model, arguments["record_id"])
        values, _shown = converted(env, editable, arguments)
        if not values:
            raise OperationRefused(env._("Give at least one value to change."))
        record.write(values)
        return answer(env, editable, record)


def declare_remove(editable):
    model = editable.model

    def remove_summary(env, arguments):
        record = find_any(env, model, arguments["record_id"])
        changes = [change(label_of(env, model, end), record[end].display_name, "") for end in editable.ends]
        changes.append(change(env._("Record"), record.display_name, env._("Removed")))
        return fields_summary(record, changes)

    @assistant_operation(
        f"{editable.name}.remove",
        f"Remove {editable.title} by its id, as its form does; refused while anything refers to it.",
        id_schema(),
        TIER_CONFIRM,
        category=editable.category,
        summary=remove_summary,
        label=_lt("Removing master data"),
        done_label=_lt("Removed master data"),
        available=may(editable, "unlink"),
        records=lambda env, arguments, data: [
            env[env[model]._fields[end].comodel_name].browse(data[end]["id"]) for end in editable.ends
        ],
        confirmation=lambda env, arguments, data: env._("%s was removed.", data["name"]),
    )
    def remove_record(env, arguments):
        record = find_any(env, model, arguments["record_id"])
        removed = {"id": record.id, "name": record.display_name}
        removed.update({end: {"id": record[end].id, "name": record[end].display_name} for end in editable.ends})
        record.unlink()
        return removed


def declare_archive(editable, archiving):
    model = editable.model

    def archive_summary(env, arguments):
        record = find_any(env, model, arguments["record_id"])
        before, after = (env._("Active"), env._("Archived")) if archiving else (env._("Archived"), env._("Active"))
        return fields_summary(record, [change(env._("Status"), before, after)])

    verb = "archive" if archiving else "unarchive"

    @assistant_operation(
        f"{editable.name}.{verb}",
        (
            f"Archive {editable.title} by its id, so it is no longer offered; refused while it is in use."
            if archiving
            else f"Unarchive {editable.title} by its id, so it is offered again."
        ),
        id_schema(),
        TIER_CONFIRM,
        category=editable.category,
        summary=archive_summary,
        label=_lt("Archiving master data") if archiving else _lt("Unarchiving master data"),
        done_label=_lt("Archived master data") if archiving else _lt("Unarchived master data"),
        available=may(editable, "archive"),
        records=records_of(editable),
        confirmation=(
            (lambda env, arguments, data: env._("%s was archived.", data["name"]))
            if archiving
            else (lambda env, arguments, data: env._("%s was unarchived.", data["name"]))
        ),
    )
    def archive_record(env, arguments):
        record = find_any(env, model, arguments["record_id"])
        if archiving:
            record.action_archive()
        else:
            record.action_unarchive()
        return answer(env, editable, record)
