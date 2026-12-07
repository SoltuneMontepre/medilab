"""The assistant's reads and changes of onboarding: the sources and organisations runs collect from, the runs with
their state and log, and the staged records they bring with their suggested matches. Changes go through the same
buttons and windows as the onboarding screens, so their checks apply, and each is confirmed by the person first. Only
while Onboarding is installed and the person may read its runs. The Settings of onboarding, such as its AI key, are
never read."""

from odoo.fields import Command, Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.services.document_reads import find_any, row
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, installed
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
)

_lt = LazyTranslate(__name__)

ONBOARDING = "onboarding"
MODULE = "sol_onboarding"
RUN = "medilab.onboarding.run"
STAGED = "medilab.onboarding.staged.record"
SOURCE = "medilab.onboarding.source"
ORGANISATION = "medilab.onboarding.organisation"
ACCEPT = "medilab.onboarding.accept"
REJECT = "medilab.onboarding.reject"
SCOPE_LINE = "scope_line"
TO_REVIEW = "to_review"
REJECTED = "rejected"
KINDS = (
    "certificate",
    "testing_field",
    "testing_method",
    "sample_type",
    "test_parameter",
    "parameter_method",
    SCOPE_LINE,
)
RUN_STATES = ("draft", "running", "done", "failed", "cancelled")
STAGED_STATES = (TO_REVIEW, "accepted", REJECTED, "superseded")
# The values accepting asks for when a staged record misses them, and what each is.
ASKED = {
    "code": ("string", "The code of a testing field to create"),
    "field_id": ("integer", "The testing field of a testing method to create"),
    "main_group_id": ("integer", "The main group of a test parameter to create"),
    "department_id": ("integer", "The department that tests a way of testing or a scope line's ways to create"),
}
RUN_FIELDS = ("organisation_id", "sector_ids", "state", "requested_by_id", "started_at", "ended_at", "staged_count")
RUN_DETAIL = (*RUN_FIELDS, "skipped_count", "scope_filename", "log")
STAGED_FIELDS = ("kind", "run_id", "display_value", "action", "state", "match_suggested", "match_note", "error")
STAGED_DETAIL = (
    *STAGED_FIELDS,
    "external_key",
    "match_score",
    "changes",
    "source_summary",
    "page_url",
    "parent_id",
    "reject_reason",
    "reviewed_by_id",
    "reviewed_at",
)
SCOPE_DETAIL = (
    "line_certificate",
    "line_field",
    "line_method",
    "line_material",
    "line_test_name",
    "line_limit",
    "scope_line_complete",
    "suggested_by",
    "suggestion_note",
    "parameter_record_ids",
    "extra_parameter_ids",
    "extra_sample_type_ids",
    "need_ids",
)


def reads_runs(env):
    return installed(MODULE)(env) and env[RUN]._has_permission("read")


def reads_staged(env):
    return installed(MODULE)(env) and env[STAGED]._has_permission("read")


def edits_runs(env):
    return installed(MODULE)(env) and env[RUN]._has_permission("edit")


def edits_staged(env):
    return installed(MODULE)(env) and env[STAGED]._has_permission("edit")


def id_schema(argument, description, extra=None, required=()):
    return {
        "type": "object",
        "properties": {argument: {"type": "integer", "description": description}, **(extra or {})},
        "required": [argument, *required],
        "additionalProperties": False,
    }


def ids_schema(extra=None, required=()):
    return {
        "type": "object",
        "properties": {
            "staged_record_ids": {
                "type": "array",
                "items": {"type": "integer", "minimum": 1},
                "minItems": 1,
                "maxItems": LIST_LIMIT,
                "description": "The staged records' ids",
            },
            **(extra or {}),
        },
        "required": ["staged_record_ids", *required],
        "additionalProperties": False,
    }


def record_ids(env, values):
    """The ids of a list argument, each once; refused unless each is a record's id, and past the most one change
    takes."""
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 1 for value in values):
        raise OperationRefused(env._("Give records by their ids."))
    ids = list(dict.fromkeys(values))
    if len(ids) > LIST_LIMIT:
        raise OperationRefused(env._("Give at most %s records at once.", LIST_LIMIT))
    return ids


def staged_records(env, arguments):
    """The staged records the change is for, every one of them among those the person may read."""
    ids = record_ids(env, arguments["staged_record_ids"])
    records = env[STAGED].search([("id", "in", ids)])
    if len(records) != len(ids):
        missing = sorted(set(ids) - set(records.ids))
        raise OperationRefused(env._("No staged records %s were found among those you may read.", missing))
    return records


def staged_row(record):
    answer = row(record, STAGED_FIELDS, True)
    if record.kind == SCOPE_LINE:
        answer["suggested_by"] = selection_label(record, "suggested_by", record.suggested_by)
    return answer


@assistant_operation(
    "onboarding.sources",
    "The organisations onboarding collects from, by a text of their name, tax id or accreditation code, with the "
    "address of their page; and the sources onboarding reads, only to a person who may read them.",
    {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "Only organisations whose name or codes have it"}},
        "additionalProperties": False,
    },
    TIER_READ,
    category=ONBOARDING,
    label=_lt("Reading onboarding sources"),
    done_label=_lt("Read onboarding sources"),
    available=reads_runs,
    records=lambda env, arguments, data: [listed(env, ORGANISATION, data["organisations"])],
)
def sources(env, arguments):
    domain = Domain.TRUE
    if text := (arguments.get("text") or "").strip():
        domain = Domain.OR(
            [Domain(name, "ilike", text) for name in ("name", "tax_id", "accreditation_code", "external_key")]
        )
    organisations = env[ORGANISATION].search(domain, limit=LIST_LIMIT)
    answer = {
        "organisation_count": env[ORGANISATION].search_count(domain),
        "organisations": [
            row(item, ("tax_id", "accreditation_code", "url", "seen_at"), True) for item in organisations
        ],
    }
    if env[SOURCE].has_access("read"):
        answer["sources"] = [
            row(item, ("host", "enabled", "page_limit", "delay_seconds", "organisations_refreshed_at"), True)
            for item in env[SOURCE].search([])
        ]
    return answer


@assistant_operation(
    "onboarding_run.list",
    "List the onboarding collection runs, latest first, optionally by state, with what each collects for, who "
    "started it, when it started and ended and how many records it staged. At most 50, with the count of all.",
    {
        "type": "object",
        "properties": {"state": {"type": "string", "enum": list(RUN_STATES), "description": "Only runs in it"}},
        "additionalProperties": False,
    },
    TIER_READ,
    category=ONBOARDING,
    label=_lt("Reading onboarding runs"),
    done_label=_lt("Read onboarding runs"),
    available=reads_runs,
    records=lambda env, arguments, data: [listed(env, RUN, data["rows"])],
)
def list_runs(env, arguments):
    domain = Domain("state", "=", arguments["state"]) if arguments.get("state") else Domain.TRUE
    runs = env[RUN].search(domain, order="id desc", limit=LIST_LIMIT)
    return {"count": env[RUN].search_count(domain), "rows": [row(run, RUN_FIELDS, True) for run in runs]}


def additions(env, run):
    """What accepting the run's staged records to review would do, by kind: how many it would create, link or update."""
    labels = dict(env[STAGED]._fields["action"]._description_selection(env))
    kinds = dict(env[STAGED]._fields["kind"]._description_selection(env))
    counts = env[STAGED]._read_group(
        [("run_id", "=", run.id), ("state", "=", TO_REVIEW)], ["kind", "action"], ["__count"]
    )
    return [
        {"kind": kinds.get(kind, kind), "action": labels.get(action, action), "count": count}
        for kind, action, count in counts
    ]


@assistant_operation(
    "onboarding_run.read",
    "One onboarding collection run by its id: what it collects for, its state, who started it and when, its counts, "
    "its collection log, how many records it staged of each kind and state, and what accepting its staged records "
    "still to review would add: how many of each kind it would create, link or update.",
    id_schema("run_id", "The run's id"),
    TIER_READ,
    category=ONBOARDING,
    label=_lt("Reading an onboarding run"),
    done_label=_lt("Read an onboarding run"),
    available=reads_runs,
    records=lambda env, arguments, data: [env[RUN].browse(data["id"])],
)
def read_run(env, arguments):
    run = find_any(env, RUN, arguments["run_id"])
    answer = row(run, RUN_DETAIL, True)
    if reads_staged(env):
        kinds = dict(env[STAGED]._fields["kind"]._description_selection(env))
        states = dict(env[STAGED]._fields["state"]._description_selection(env))
        answer["staged"] = [
            {"kind": kinds.get(kind, kind), "state": states.get(state, state), "count": count}
            for kind, state, count in env[STAGED]._read_group([("run_id", "=", run.id)], ["kind", "state"], ["__count"])
        ]
        answer["would_add"] = additions(env, run)
    return answer


@assistant_operation(
    "onboarding_staged_record.list",
    "List staged records of onboarding, optionally of a run, of a kind, in a state, with a suggested match still to "
    "confirm, or whose value has a text: each with its kind, value, proposed action (create, link or update), state, "
    "suggested match and why, and for a scope line whether the rules or the AI suggested its parameters. At most 50, "
    "with the count of all.",
    {
        "type": "object",
        "properties": {
            "run_id": {"type": "integer", "description": "Only the run's"},
            "kind": {"type": "string", "enum": list(KINDS)},
            "state": {"type": "string", "enum": list(STAGED_STATES)},
            "match_to_confirm": {"type": "boolean", "description": "Only those with a suggested match to confirm"},
            "text": {"type": "string", "description": "Only those whose key or value has it"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category=ONBOARDING,
    label=_lt("Reading staged records"),
    done_label=_lt("Read staged records"),
    available=reads_staged,
    records=lambda env, arguments, data: [listed(env, STAGED, data["rows"])],
)
def list_staged(env, arguments):
    domain = Domain.TRUE
    for name in ("run_id", "kind", "state"):
        if arguments.get(name):
            domain &= Domain(name, "=", arguments[name])
    if arguments.get("match_to_confirm"):
        domain &= Domain("match_suggested", "=", True) & Domain("state", "=", TO_REVIEW)
    if text := (arguments.get("text") or "").strip():
        domain &= Domain("external_key", "ilike", text)
    records = env[STAGED].search(domain, limit=LIST_LIMIT)
    return {"count": env[STAGED].search_count(domain), "rows": [staged_row(record) for record in records]}


def catalogue_lines(env, record):
    """The certificate lines the laboratory already has for a staged scope line: of the certificate its staged
    certificate became or matches, by the method its staged method became or matches."""
    certificate, method = record.parent_id, record._line_needs()[0]
    if certificate.record_model != MODEL_ACCREDITATION_CERTIFICATE or not certificate.record_id or not method.record_id:
        return []
    lines = env[MODEL_ACCREDITATION_SCOPE_LINE].search(
        [("certificate_id", "=", certificate.record_id), ("method_id", "=", method.record_id)]
    )
    return [
        {
            "id": line.id,
            "certificate": line.certificate_id.display_name,
            "method": line.method_id.display_name,
            "parameters": [{"id": item.id, "name": item.display_name} for item in line.parameter_ids],
            "sample_types": [{"id": item.id, "name": item.display_name} for item in line.sample_type_ids],
        }
        for line in lines
    ]


@assistant_operation(
    "onboarding_staged_record.read",
    "One staged record of onboarding by its id: its kind, value, proposed action, state, suggested match and why, "
    "what it changes on a matched record, the source's values and page, and its children. For a scope line also its "
    "certificate, method, material, test and limit as the list gives them, whether it is complete, the parameters "
    "suggested and whether the rules or the AI suggested them, the parameters and sample types picked, the staged "
    "records it needs, and beside it the lines the laboratory's certificate already has for its method.",
    id_schema("staged_record_id", "The staged record's id"),
    TIER_READ,
    category=ONBOARDING,
    label=_lt("Reading a staged record"),
    done_label=_lt("Read a staged record"),
    available=reads_staged,
    records=lambda env, arguments, data: [env[STAGED].browse(data["id"])],
)
def read_staged(env, arguments):
    record = find_any(env, STAGED, arguments["staged_record_id"])
    answer = row(record, STAGED_DETAIL, True)
    answer["children"] = [staged_row(child) for child in record.child_ids[:LIST_LIMIT]]
    if record.kind == SCOPE_LINE:
        answer.update(row(record, SCOPE_DETAIL, True))
        answer["catalogue_lines"] = catalogue_lines(env, record)
    return answer


def state_summary(env, records, after):
    """Each staged record with its state before and after the change."""
    labels = dict(env[STAGED]._fields["state"]._description_selection(env))
    return fields_summary(
        records if len(records) == 1 else records.browse(),
        [change(record._describe(), labels.get(record.state), labels.get(after)) for record in records],
    )


def match_summary(env, records, keep):
    """Each staged record with its suggested match before and after confirming or clearing it."""
    targets = records._match_targets()
    confirmed, cleared = env._("Confirmed"), env._("Create a new record")
    return fields_summary(
        targets if len(targets) == 1 else targets.browse(),
        [change(target._describe(), target.match_note, confirmed if keep else cleared) for target in targets],
    )


def staged_answer(env, records):
    return {"rows": [staged_row(record) for record in records.exists()]}


def run_summary(env, arguments, after):
    run = find_any(env, RUN, arguments["run_id"])
    return fields_summary(
        run, [change(env._("Status"), selection_label(run, "state", run.state), selection_label(run, "state", after))]
    )


@assistant_operation(
    "onboarding_run.start",
    "Start a draft onboarding collection run, which collects from its organisation, sectors or scope file. Only one "
    "run runs at a time.",
    id_schema("run_id", "The run's id"),
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=lambda env, arguments: run_summary(env, arguments, "running"),
    label=_lt("Starting an onboarding run"),
    done_label=_lt("Started an onboarding run"),
    available=edits_runs,
    records=lambda env, arguments, data: [env[RUN].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._("Collection run %s was started.", data["name"]),
)
def start_run(env, arguments):
    find_any(env, RUN, arguments["run_id"]).action_start()
    return read_run(env, arguments)


@assistant_operation(
    "onboarding_run.cancel",
    "Cancel a running onboarding collection run; what it staged stays to review.",
    id_schema("run_id", "The run's id"),
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=lambda env, arguments: run_summary(env, arguments, "cancelled"),
    label=_lt("Cancelling an onboarding run"),
    done_label=_lt("Cancelled an onboarding run"),
    available=edits_runs,
    records=lambda env, arguments, data: [env[RUN].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._("Collection run %s was cancelled.", data["name"]),
)
def cancel_run(env, arguments):
    find_any(env, RUN, arguments["run_id"]).action_cancel()
    return read_run(env, arguments)


def accept_summary(env, arguments):
    records = staged_records(env, arguments)
    summary = state_summary(env, records, "accepted")
    asked = records._asked_values()
    for key in ASKED:
        if key in asked and arguments.get(key):
            value = arguments[key]
            if key != "code":
                field = env[ACCEPT]._fields[key]
                value = find_any(env, field.comodel_name, value).display_name
            summary["changes"].append(change(env[ACCEPT]._fields[key]._description_string(env), "", value))
    return summary


@assistant_operation(
    "onboarding_staged_record.accept",
    "Accept staged records to review, turning each into Laboratory master data by its proposed action, with the "
    "records each needs first. When one misses a value accepting asks for (a testing field's code, a method's "
    "testing field, a parameter's main group, a way's department), give it, else the accept is refused naming what "
    "is missing. A scope line is accepted only when complete and with no suggested match to confirm.",
    ids_schema({key: {"type": kind, "description": description} for key, (kind, description) in ASKED.items()}),
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=accept_summary,
    label=_lt("Accepting staged records"),
    done_label=_lt("Accepted staged records"),
    available=edits_staged,
    records=lambda env, arguments, data: [listed(env, STAGED, data["rows"])],
    confirmation=lambda env, arguments, data: env._(
        "Staged records accepted: %(accepted)s of %(all)s.", accepted=data["accepted"], all=len(data["rows"])
    ),
)
def accept_staged(env, arguments):
    records = staged_records(env, arguments)
    asked = records._asked_values()
    missing = [key for key in asked if not arguments.get(key)]
    if missing:
        labels = [env[ACCEPT]._fields[key]._description_string(env) for key in missing]
        raise OperationRefused(env._("Accepting these records needs: %s.", ", ".join(labels)))
    wizard = env[ACCEPT].create(
        {"staged_record_ids": [Command.set(records.ids)], **{key: arguments[key] for key in asked}}
    )
    wizard.action_confirm()
    answer = staged_answer(env, records)
    answer["accepted"] = len(records.exists().filtered(lambda record: record.state == "accepted"))
    return answer


@assistant_operation(
    "onboarding_staged_record.reject",
    "Reject staged records to review, with the reason, so they are not added.",
    ids_schema({"reason": {"type": "string", "description": "Why they are rejected"}}, ("reason",)),
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=lambda env, arguments: state_summary(env, staged_records(env, arguments), REJECTED),
    label=_lt("Rejecting staged records"),
    done_label=_lt("Rejected staged records"),
    available=edits_staged,
    records=lambda env, arguments, data: [listed(env, STAGED, data["rows"])],
    confirmation=lambda env, arguments, data: env._("Staged records rejected: %s.", len(data["rows"])),
)
def reject_staged(env, arguments):
    records = staged_records(env, arguments)
    wizard = env[REJECT].create({"staged_record_ids": [Command.set(records.ids)], "reason": arguments["reason"]})
    wizard.action_confirm()
    return staged_answer(env, records)


@assistant_operation(
    "onboarding_staged_record.reopen",
    "Reopen rejected staged records, so they are to review again.",
    ids_schema(),
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=lambda env, arguments: state_summary(env, staged_records(env, arguments), TO_REVIEW),
    label=_lt("Reopening staged records"),
    done_label=_lt("Reopened staged records"),
    available=edits_staged,
    records=lambda env, arguments, data: [listed(env, STAGED, data["rows"])],
    confirmation=lambda env, arguments, data: env._("Staged records reopened: %s.", len(data["rows"])),
)
def reopen_staged(env, arguments):
    records = staged_records(env, arguments)
    records.action_reopen()
    return staged_answer(env, records)


@assistant_operation(
    "onboarding_staged_record.confirm_match",
    "Confirm the suggested matches of staged records to review, or of the records the scope lines among them need, "
    "so each links or updates its matched record.",
    ids_schema(),
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=lambda env, arguments: match_summary(env, staged_records(env, arguments), True),
    label=_lt("Confirming suggested matches"),
    done_label=_lt("Confirmed suggested matches"),
    available=edits_staged,
    records=lambda env, arguments, data: [listed(env, STAGED, data["rows"])],
    confirmation=lambda env, arguments, data: env._("The suggested matches were confirmed."),
)
def confirm_matches(env, arguments):
    records = staged_records(env, arguments)
    records.action_confirm_matches()
    return staged_answer(env, records)


@assistant_operation(
    "onboarding_staged_record.clear_match",
    "Clear the suggested matches of staged records to review, or of the records the scope lines among them need, so "
    "each proposes to create its record.",
    ids_schema(),
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=lambda env, arguments: match_summary(env, staged_records(env, arguments), False),
    label=_lt("Clearing suggested matches"),
    done_label=_lt("Cleared suggested matches"),
    available=edits_staged,
    records=lambda env, arguments, data: [listed(env, STAGED, data["rows"])],
    confirmation=lambda env, arguments, data: env._("The suggested matches were cleared."),
)
def clear_matches(env, arguments):
    records = staged_records(env, arguments)
    records.action_clear_matches()
    return staged_answer(env, records)


PICK_ARGUMENTS = id_schema(
    "staged_record_id",
    "The staged scope line's id",
    {
        "parameter_ids": {
            "type": "array",
            "items": {"type": "integer", "minimum": 1},
            "description": "The Laboratory test parameters picked for it, replacing those picked before",
        },
        "sample_type_ids": {
            "type": "array",
            "items": {"type": "integer", "minimum": 1},
            "description": "The Laboratory sample types picked for it besides its material's, replacing those before",
        },
    },
)
PICKS = {
    "parameter_ids": ("extra_parameter_ids", MODEL_TEST_PARAMETER),
    "sample_type_ids": ("extra_sample_type_ids", MODEL_SAMPLE_TYPE),
}


def scope_line_of(env, arguments):
    record = find_any(env, STAGED, arguments["staged_record_id"])
    if record.kind != SCOPE_LINE or record.state != TO_REVIEW:
        raise OperationRefused(env._("Only a staged scope line to review has parameters and sample types to pick."))
    return record


def picks(env, arguments):
    """The records picked, by the scope line's field, every one among those the person may read."""
    chosen = {}
    for argument, (field, model) in PICKS.items():
        if argument in arguments:
            ids = record_ids(env, arguments[argument])
            found = env[model].search([("id", "in", ids)])
            if len(found) != len(ids):
                raise OperationRefused(env._("Some of the records picked were not found among those you may read."))
            chosen[field] = found
    if not chosen:
        raise OperationRefused(env._("Give the parameters or the sample types to pick."))
    return chosen


def names(records):
    return ", ".join(records.mapped("display_name"))


def pick_summary(env, arguments):
    record = scope_line_of(env, arguments)
    return fields_summary(
        record,
        [
            change(record._fields[field]._description_string(env), names(record[field]), names(found))
            for field, found in picks(env, arguments).items()
        ],
    )


@assistant_operation(
    "onboarding_staged_record.pick",
    "Pick the Laboratory test parameters, or the sample types besides its material's, of a staged scope line to "
    "review, as the scope line form does; each list given replaces the one picked before.",
    PICK_ARGUMENTS,
    TIER_CONFIRM,
    category=ONBOARDING,
    summary=pick_summary,
    label=_lt("Picking a scope line's parameters"),
    done_label=_lt("Picked a scope line's parameters"),
    available=edits_staged,
    records=lambda env, arguments, data: [env[STAGED].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._("The picks of scope line %s were saved.", data["name"]),
)
def pick_scope_line(env, arguments):
    record = scope_line_of(env, arguments)
    record.write({field: [Command.set(found.ids)] for field, found in picks(env, arguments).items()})
    return read_staged(env, arguments)
