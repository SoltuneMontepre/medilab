"""The generic list and read of a document type of the declared table: searched and read as the person, with the
fields the table names for it, less those it withholds from them; values as the screen shows them and times in the
person's time zone."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.tools import html2plaintext
from odoo.tools.misc import format_amount

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT
from odoo.addons.sol_assistant.services.operations import OperationRefused, installed
from odoo.addons.sol_assistant.services.read_specs import BY_USER, LABORATORY, laboratory_work
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import localized, required_datetime
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

# The most records of a to-many field a read gives, and the most characters of a text.
RELATED_LIMIT = 20
TEXT_LIMIT = 2000
TO_MANY = ("one2many", "many2many")


def available(spec):
    """Whether the type exists in the person's database and they may read some of it."""
    present = installed(spec.module) if spec.module != LABORATORY else None

    def check(env):
        if present and not present(env):
            return False
        return spec.model in env and env[spec.model].has_access("read")

    return check


def shown_fields(env, spec, names):
    """The fields of the names the person is given: those the model has, that no field group hides from them and that
    the table does not withhold from them."""
    model = env[spec.model]
    shown = []
    for name in names:
        field = model._fields.get(name)
        if field is None or not model._has_field_access(field, "read"):
            continue
        check = spec.withheld.get(name)
        if check and not check(env):
            continue
        shown.append(name)
    return shown


def labels(env, spec, names):
    """The label of each field, in the person's language."""
    model = env[spec.model]
    return {name: model._fields[name]._description_string(env) for name in names}


def readable(records):
    """The records the person may read; none when they may not read the model."""
    try:
        return records._filtered_access("read")
    except AccessError:
        return records.browse()


def reference(record):
    try:
        return {"id": record.id, "name": record.display_name or ""}
    except AccessError:
        return None


def value_of(record, name, with_time):
    """A field's value as the screen shows it: a label for a choice, a name and id for a record, the date alone for
    a person not given a time of day."""
    field = record._fields[name]
    value = record[name]
    kind = field.type
    if kind == "many2one":
        return reference(value) if value and readable(value) else None
    if kind in TO_MANY:
        shown = readable(value)
        items = [item for item in (reference(record) for record in shown[:RELATED_LIMIT]) if item]
        return {"count": len(shown), "items": items} if len(shown) > RELATED_LIMIT else items
    if kind == "selection":
        return selection_label(record, name, value) if value else ""
    if kind == "datetime":
        if not value:
            return False
        if not with_time:
            return fields.Datetime.context_timestamp(record, value).date().isoformat()
        return required_datetime(value).replace(tzinfo=UTC).isoformat()
    if kind == "date":
        return value.isoformat() if value else False
    if kind == "monetary":
        currency_name = field.currency_field or "currency_id"
        currency = record[currency_name] if currency_name in record._fields else record.env.company.currency_id
        return format_amount(record.env, value or 0.0, currency or record.env.company.currency_id)
    if kind == "html":
        return html2plaintext(value or "")[:TEXT_LIMIT]
    if kind in ("char", "text"):
        return (value or "")[:TEXT_LIMIT]
    if kind == "reference":
        return reference(value) if value else None
    if kind in ("binary", "json", "properties"):
        return None
    return value


def row(record, names, with_time):
    """The record's id, the values of its fields and its name: its own name field when it has one filled, else its
    display name, so a record whose name is optional, such as a certificate known by its number, is still named."""
    values = {name: value_of(record, name, with_time) for name in names}
    return {"id": record.id, **values, "name": values.get("name") or record.display_name or ""}


def utc_start(env, day):
    """The start of a day of the person's time zone, in UTC, as MediLab keeps times."""
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC).replace(tzinfo=None)


def date_domain(env, model, field_name, arguments):
    """The records whose date is between the dates, given as the person's days."""
    domain = Domain.TRUE
    is_datetime = model._fields[field_name].type == "datetime"
    try:
        first = arguments.get("date_from") and fields.Date.to_date(arguments["date_from"])
        last = arguments.get("date_to") and fields.Date.to_date(arguments["date_to"])
    except ValueError as error:
        raise OperationRefused(env._("A date must be written as YYYY-MM-DD.")) from error
    if first:
        domain &= Domain(field_name, ">=", utc_start(env, first) if is_datetime else first)
    if last:
        if is_datetime:
            domain &= Domain(field_name, "<", utc_start(env, last + timedelta(days=1)))
        else:
            domain &= Domain(field_name, "<=", last)
    return domain


def list_schema(spec):
    """The arguments a list of the type takes: its fixed filters, a text, a page."""
    properties = {
        "text": {"type": "string", "description": "Only those whose name or code has this text"},
        "offset": {"type": "integer", "minimum": 0, "description": "How many to skip, for the next page"},
    }
    if spec.status:
        properties["status"] = {"type": "string", "description": f"Only those with this {spec.status} value"}
    if spec.date:
        properties["date_from"] = {
            "type": "string",
            "description": f"Only those whose {spec.date} is on or after this day, YYYY-MM-DD",
        }
        properties["date_to"] = {
            "type": "string",
            "description": f"Only those whose {spec.date} is on or before this day, YYYY-MM-DD",
        }
    if spec.mine:
        properties["mine"] = {"type": "boolean", "description": "Only the person's own"}
    if spec.department:
        properties["my_department"] = {"type": "boolean", "description": "Only those of the person's department"}
    properties["archived"] = {"type": "boolean", "description": "Only archived ones, where the type can be archived"}
    for argument, _field_name, meaning in spec.related:
        properties[argument] = {"type": "integer", "description": f"Only those of {meaning}, by its id"}
    for argument, _field_name, meaning in spec.flags:
        properties[argument] = {"type": "boolean", "description": f"Only those where {meaning}"}
    return {"type": "object", "properties": properties, "additionalProperties": False}


def read_schema():
    return {
        "type": "object",
        "properties": {"record_id": {"type": "integer", "description": "The record's id, from a list or a lookup"}},
        "required": ["record_id"],
        "additionalProperties": False,
    }


def searchable_code(field):
    """Whether a model's code field is text a search can compare, not one computed only for the screen."""
    return field is not None and field.type == "char" and field._description_searchable


def searchable_name(model, depth=3):
    """Whether a search by display name compares text: the model names its records by a searchable field, following a
    name taken from a linked record, such as a plan move named after its booking, which has no name of its own."""
    if model._rec_names_search:
        return True
    field = model._fields.get(model._rec_name or "")
    if field is None or not field._description_searchable:
        return False
    if field.type == "many2one":
        return depth > 0 and searchable_name(model.env[field.comodel_name], depth - 1)
    return True


def text_domain(env, spec, text):
    """The records of the type a text finds: by their name as the type's own search reads it, their code, and the
    fields the table names, such as a scope line's certificate number; none when the type has no such text."""
    model = env[spec.model]
    names = list(spec.searched)
    if searchable_name(model):
        names.append("display_name")
    if searchable_code(model._fields.get("code")):
        names.append("code")
    return Domain.OR(Domain(name, "ilike", text) for name in names)


def list_domain(env, spec, arguments):
    model = env[spec.model]
    domain = Domain.TRUE
    if text := (arguments.get("text") or "").strip():
        domain &= text_domain(env, spec, text)
    if arguments.get("status"):
        values = dict(model._fields[spec.status]._description_selection(env))
        if arguments["status"] not in values:
            raise OperationRefused(
                env._("The status must be one of %s.", ", ".join(f"{key} ({label})" for key, label in values.items()))
            )
        domain &= Domain(spec.status, "=", arguments["status"])
    if spec.date:
        domain &= date_domain(env, model, spec.date, arguments)
    if spec.mine and arguments.get("mine"):
        field_name, kind = spec.mine
        domain &= Domain(field_name, "=", env.uid if kind == BY_USER else env[MODEL_PERSON]._current().id)
    if spec.department and arguments.get("my_department"):
        department = env[MODEL_PERSON]._current().department_id
        if not department:
            raise OperationRefused(env._("You belong to no department."))
        domain &= Domain(spec.department, "=", department.id)
    if arguments.get("archived") and "active" in model._fields:
        domain &= Domain("active", "=", False)
    for argument, field_name, _meaning in spec.related:
        if arguments.get(argument):
            operator = "in" if model._fields[field_name].type in TO_MANY else "="
            domain &= Domain(field_name, operator, [arguments[argument]] if operator == "in" else arguments[argument])
    for argument, field_name, _meaning in spec.flags:
        if arguments.get(argument):
            if not model._has_field_access(model._fields[field_name], "read"):
                raise OperationRefused(env._("You may not filter by %s.", model._fields[field_name].string))
            domain &= Domain(field_name, "=", True)
    return domain


def list_records(env, spec, arguments):
    """At most LIST_LIMIT records of the type the person may read, with the count of all."""
    model = env[spec.model]
    if arguments.get("archived"):
        model = model.with_context(active_test=False)
    domain = list_domain(env, spec, arguments)
    found = model.search(domain, order=spec.order, offset=arguments.get("offset", 0), limit=LIST_LIMIT)
    names = shown_fields(env, spec, spec.list_fields)
    with_time = laboratory_work(env)
    return localized(
        env,
        {
            "count": model.search_count(domain),
            "labels": labels(env, spec, names),
            "rows": [row(record, names, with_time) for record in found],
        },
    )


def find_any(env, model, record_id):
    """The record of the model with that id, archived or not, among those the person may read."""
    record = env[model].with_context(active_test=False).search([("id", "=", record_id)], limit=1)
    if not record:
        raise OperationRefused(env._("No record %(id)s was found among those you may read.", id=record_id))
    return record


def read_record(env, spec, arguments):
    """One record of the type as its form shows it to the person."""
    record = find_any(env, spec.model, arguments["record_id"])
    names = shown_fields(env, spec, spec.read_fields)
    return localized(
        env,
        {"labels": labels(env, spec, names), "record": row(record, names, laboratory_work(env))},
    )
