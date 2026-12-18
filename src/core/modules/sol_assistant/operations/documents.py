"""The assistant's list and read of every document type the declared table of read_specs names: one pair of
operations per type, each with the type's fixed fields and filters, unless an operation module declares that list
or read by hand. No operation takes a model, a domain or a field list."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services.document_reads import (
    available,
    list_records,
    list_schema,
    read_record,
    read_schema,
)
from odoo.addons.sol_assistant.services.operations import assistant_operation, declared_operations
from odoo.addons.sol_assistant.services.read_specs import DOCUMENT_TYPES, LIST, READ
from odoo.addons.sol_assistant.services.records import listed

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


def list_description(spec):
    filters = [f"by its {spec.status}"] if spec.status else []
    if spec.date:
        filters.append(f"by a range of its {spec.date}")
    if spec.mine:
        filters.append("the person's own")
    if spec.department:
        filters.append("the person's department's")
    filters += [f"by {meaning}" for _argument, _field, meaning in spec.related]
    filters += [f"those where {meaning}" for _argument, _field, meaning in spec.flags]
    return (
        f"List the records of which each is {spec.title}, as their list shows them, among those the person may read; "
        f"optionally only those whose name or code has a text, archived ones, {', '.join(filters) or 'none other'}. "
        "Returns at most 50 with the count of all, and the label of each field."
    )


def declare(spec):
    """Register the type's list and read, except one an operation module already declares by hand."""
    declared = declared_operations()
    if LIST in spec.operations and f"{spec.name}.list" not in declared:

        @assistant_operation(
            f"{spec.name}.list",
            list_description(spec),
            list_schema(spec),
            TIER_READ,
            category=spec.category,
            label=_lt("Reading a list of records"),
            done_label=_lt("Read a list of records"),
            available=available(spec),
            records=lambda env, arguments, data: [listed(env, spec.model, data["rows"])],
        )
        def list_documents(env, arguments):
            return list_records(env, spec, arguments)

    if READ in spec.operations and f"{spec.name}.read" not in declared:

        @assistant_operation(
            f"{spec.name}.read",
            f"Read one record of which each is {spec.title}, by its id, as its form shows it to the person, with the "
            "label of each field. A record of another record is given as its id and name, to read it in turn.",
            read_schema(),
            TIER_READ,
            category=spec.category,
            label=_lt("Reading a record"),
            done_label=_lt("Read a record"),
            available=available(spec),
            records=lambda env, arguments, data: [env[spec.model].browse(data["record"]["id"])],
        )
        def read_document(env, arguments):
            return read_record(env, spec, arguments)


for document_type in DOCUMENT_TYPES:
    declare(document_type)
