"""The assistant's reads of onboarding: the collection runs with their state and log, and the staged records they
bring with their suggested matches, so an administrator learns what waits for review and opens it. Accepting,
rejecting and every other change stay on onboarding's own screens. Only while Onboarding is installed and the person
may read its runs."""

from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.document_reads import find_any, row
from odoo.addons.sol_assistant.services.operations import assistant_operation, installed
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_ACCREDITATION_CERTIFICATE, MODEL_ACCREDITATION_SCOPE_LINE

_lt = LazyTranslate(__name__)

ONBOARDING = "onboarding"
MODULE = "sol_onboarding"
RUN = "medilab.onboarding.run"
STAGED = "medilab.onboarding.staged.record"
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

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *((RUN, name) for name in (*RUN_DETAIL, "_has_permission")),
    *(
        (STAGED, name)
        for name in (
            *STAGED_DETAIL,
            *SCOPE_DETAIL,
            "child_ids",
            "record_model",
            "record_id",
            "_line_needs",
            "_has_permission",
        )
    ),
    *(
        (MODEL_ACCREDITATION_SCOPE_LINE, name)
        for name in ("certificate_id", "method_id", "parameter_ids", "sample_type_ids")
    ),
]


def reads_runs(env):
    return installed(MODULE)(env) and env[RUN]._has_permission("read")


def reads_staged(env):
    return installed(MODULE)(env) and env[STAGED]._has_permission("read")


def id_schema(argument, description):
    return {
        "type": "object",
        "properties": {argument: {"type": "integer", "description": description}},
        "required": [argument],
        "additionalProperties": False,
    }


def staged_row(record):
    answer = row(record, STAGED_FIELDS, True)
    if record.kind == SCOPE_LINE:
        answer["suggested_by"] = selection_label(record, "suggested_by", record.suggested_by)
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
