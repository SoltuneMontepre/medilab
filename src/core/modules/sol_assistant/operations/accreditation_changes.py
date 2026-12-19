"""The assistant's changes to accreditation: certificates with their dates, completing a scope line, registrations and
designations, and importing scope lines into a certificate through the Import Scope Lines window, whose own checks
apply. Nothing is read from a certificate's file: every code, parameter and sample type comes from the conversation. A
certificate, a scope line or a registration is never deleted."""

from odoo.fields import Command
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM
from odoo.addons.sol_assistant.services.document_reads import find_any
from odoo.addons.sol_assistant.services.master_data_edits import DAY, RECORDS, TEXT, Editable, declare
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.read_specs import MASTER_DATA
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, line, warning
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_CERTIFICATE_IMPORT,
    MODEL_ACCREDITATION_CERTIFICATE_IMPORT_LINE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_QUALITY_REGISTRATION,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_FIELD,
    MODEL_TESTING_METHOD,
)

_lt = LazyTranslate(__name__)

EDITABLES = (
    Editable(
        "accreditation_certificate",
        MODEL_ACCREDITATION_CERTIFICATE,
        "an accreditation certificate: its number, issuing body and validity dates; changing the dates or archiving "
        "it recomputes which open tests are accredited",
        {"code": TEXT, "issuing_body": TEXT, "valid_from": DAY, "valid_until": DAY},
        required=("code",),
        archive=True,
    ),
    Editable(
        "accreditation_scope_line",
        MODEL_ACCREDITATION_SCOPE_LINE,
        "a line of a certificate's scope, completing its parameters and sample types",
        {"parameter_ids": RECORDS, "sample_type_ids": RECORDS},
        ends=("certificate_id", "method_id"),
        create=False,
    ),
    Editable(
        "quality_registration",
        MODEL_QUALITY_REGISTRATION,
        "a registration or designation: its code, name, authority, validity dates, the mark printed after its "
        "parameters and the ways of testing it covers",
        {
            "code": TEXT,
            "name": TEXT,
            "issuing_authority": TEXT,
            "valid_from": DAY,
            "valid_until": DAY,
            "report_mark": TEXT,
            "parameter_method_ids": RECORDS,
        },
        required=("name",),
        archive=True,
    ),
)

for editable_kind in EDITABLES:
    declare(editable_kind)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_ACCREDITATION_CERTIFICATE, name)
        for name in ("code", "issuing_body", "valid_from", "valid_until", "scope_line_ids", "_has_permission")
    ),
    *(
        (MODEL_ACCREDITATION_SCOPE_LINE, name)
        for name in ("certificate_id", "method_id", "method_id.code", "parameter_ids", "sample_type_ids")
    ),
    *(
        (MODEL_QUALITY_REGISTRATION, name)
        for name in (
            "code",
            "name",
            "issuing_authority",
            "valid_from",
            "valid_until",
            "report_mark",
            "parameter_method_ids",
        )
    ),
    (MODEL_TESTING_METHOD, "code"),
    *(
        (MODEL_ACCREDITATION_CERTIFICATE_IMPORT, name)
        for name in ("certificate_id", "field_id", "lang", "line_ids", "action_import")
    ),
    *(
        (MODEL_ACCREDITATION_CERTIFICATE_IMPORT_LINE, name)
        for name in ("code", "name", "parameter_ids", "sample_type_ids")
    ),
]


def ids_of(env, row_number, value, model):
    """The records of a row's list of ids, every one among those the person may read."""
    if not isinstance(value, list) or any(
        not isinstance(item, int) or isinstance(item, bool) or item < 1 for item in value
    ):
        raise OperationRefused(env._("Give the records of row %s by their ids.", row_number))
    found = env[model].search([("id", "in", value)])
    if len(found) != len(set(value)):
        raise OperationRefused(env._("Some records of row %s were not found among those you may read.", row_number))
    return found


def import_rows(env, arguments):
    """The rows to import, each its code, title, parameters and sample types; refused, as the window refuses, when a
    row has no code, no parameter or no sample type."""
    rows = arguments["rows"]
    if not isinstance(rows, list) or not rows or len(rows) > LIST_LIMIT:
        raise OperationRefused(env._("Give between 1 and %s rows to import.", LIST_LIMIT))
    return [import_row(env, number, given) for number, given in enumerate(rows, start=1)]


def import_row(env, number, given):
    """One row to import, read as import_rows() gives it."""
    if not isinstance(given, dict):
        raise OperationRefused(env._("Row %s is not a scope line.", number))
    code = given.get("code")
    if not isinstance(code, str) or not code.strip():
        raise OperationRefused(env._("Row %s has no code. Nothing was imported.", number))
    name = given.get("name")
    if name is not None and not isinstance(name, str):
        raise OperationRefused(env._("The title of row %s must be a text.", number))
    parameters = ids_of(env, number, given.get("parameter_ids") or [], MODEL_TEST_PARAMETER)
    sample_types = ids_of(env, number, given.get("sample_type_ids") or [], MODEL_SAMPLE_TYPE)
    if not parameters or not sample_types:
        raise OperationRefused(
            env._("Row %s needs at least one parameter and one sample type. Nothing was imported.", number)
        )
    return {"code": code.strip(), "name": (name or "").strip(), "parameters": parameters, "types": sample_types}


def import_summary(env, arguments):
    """The lines the import adds, each with its method as existing or new, and the rows the certificate already has."""
    certificate = find_any(env, MODEL_ACCREDITATION_CERTIFICATE, arguments["certificate_id"])
    field = find_any(env, MODEL_TESTING_FIELD, arguments["field_id"])
    rows = import_rows(env, arguments)
    existing = (
        env[MODEL_TESTING_METHOD]
        .with_context(active_test=False)
        .search([("code", "in", [row["code"] for row in rows])])
    )
    by_code = {method.code: method for method in existing}
    scope = {
        (item.method_id.code, frozenset(item.parameter_ids.ids), frozenset(item.sample_type_ids.ids))
        for item in certificate.scope_line_ids
    }
    lines, warnings = [], []
    for row in rows:
        key = (row["code"], frozenset(row["parameters"].ids), frozenset(row["types"].ids))
        if key in scope:
            warnings.append(
                warning(
                    env._(
                        "%s with these parameters and sample types is already on the certificate; it is not added again.",
                        row["code"],
                    )
                )
            )
            continue
        scope.add(key)
        method = by_code.get(row["code"])
        lines.append(
            line(
                "added",
                row["code"],
                [
                    change(
                        env._("Testing Method"),
                        "",
                        method.display_name if method else env._("New: %s", row["name"] or row["code"]),
                    ),
                    change(env._("Parameters"), "", ", ".join(row["parameters"].mapped("display_name"))),
                    change(env._("Sample Types"), "", ", ".join(row["types"].mapped("display_name"))),
                ],
            )
        )
    if any(row["code"] not in by_code for row in rows):
        warnings.append(
            warning(env._("New methods are created without steps, in the testing field %s.", field.display_name))
        )
    return fields_summary(certificate, [], lines=lines, warnings=warnings)


def imports(env):
    certificates = env[MODEL_ACCREDITATION_CERTIFICATE]
    return certificates._has_permission("edit") and env[MODEL_ACCREDITATION_SCOPE_LINE].has_access("create")


@assistant_operation(
    "accreditation_certificate.import_scope",
    "Import scope lines into an accreditation certificate, as its Import Scope Lines window does: each row a standard "
    "code with an optional title, and the parameters and sample types it covers. A code the laboratory has links its "
    "method unchanged; a new code creates a method without steps in the testing field given; a line the certificate "
    "already has is not added again. A row without a code, a parameter or a sample type refuses the whole import: "
    "ask for what is missing, never guess it.",
    {
        "type": "object",
        "properties": {
            "certificate_id": {"type": "integer", "description": "The certificate's id"},
            "field_id": {"type": "integer", "description": "The id of the testing field of the methods it creates"},
            "rows": {
                "type": "array",
                "maxItems": LIST_LIMIT,
                "items": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "The standard's code, such as TCVN 6492:2011"},
                        "name": {"type": "string", "description": "The method's title; its code when left out"},
                        "parameter_ids": {"type": "array", "items": {"type": "integer", "minimum": 1}},
                        "sample_type_ids": {"type": "array", "items": {"type": "integer", "minimum": 1}},
                    },
                    "required": ["code", "parameter_ids", "sample_type_ids"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["certificate_id", "field_id", "rows"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=MASTER_DATA,
    summary=import_summary,
    label=_lt("Importing scope lines"),
    done_label=_lt("Imported scope lines"),
    available=imports,
    records=lambda env, arguments, data: [env[MODEL_ACCREDITATION_CERTIFICATE].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "Scope lines added to %(certificate)s: %(count)s.", certificate=data["name"], count=data["added"]
    ),
)
def import_scope(env, arguments):
    certificate = find_any(env, MODEL_ACCREDITATION_CERTIFICATE, arguments["certificate_id"])
    rows = import_rows(env, arguments)
    before = len(certificate.scope_line_ids)
    wizard = env[MODEL_ACCREDITATION_CERTIFICATE_IMPORT].create(
        {
            "certificate_id": certificate.id,
            "field_id": arguments["field_id"],
            "lang": env.lang or env.user.lang,
            "line_ids": [
                Command.create(
                    {
                        "code": row["code"],
                        "name": row["name"],
                        "parameter_ids": [Command.set(row["parameters"].ids)],
                        "sample_type_ids": [Command.set(row["types"].ids)],
                    }
                )
                for row in rows
            ],
        }
    )
    wizard.action_import()
    certificate.invalidate_recordset(["scope_line_ids"])
    return {"id": certificate.id, "name": certificate.display_name, "added": len(certificate.scope_line_ids) - before}
