"""The assistant's reads of test requests and samples, answered by Medilab Mobile's details of them and the sample
form's own fields. Only a person who reads every test request is given a sample's customer, the customer's name for
it and its photos, as on the screens."""

from odoo import fields
from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_TEST, MODEL_TASK

CATEGORY = "requests-samples"
# What Medilab Mobile's detail of a sample gives that the sample's form shows too.
DETAIL_FIELDS = (
    "id",
    "code",
    "status",
    "sample_type",
    "physical_state",
    "form",
    "container",
    "storage_location",
    "sampling_location",
    "note",
    "customer",
    "customer_sample_name",
    "label_printed",
    "handover_departments",
    "can_collect_again",
)
# The samples each list shows, by where they are on their way; those to dispose of or to return are found among
# these and kept by the sample's own rule.
SAMPLE_LISTS = {
    "expected": Domain("status", "=", "expected"),
    "collecting": Domain("status", "=", "collecting"),
    "on_hold": Domain("status", "=", "on_hold"),
    "received": Domain("status", "=", "received"),
    "in_department": Domain("status", "in", ("in_department", "testing")),
    "short": Domain("missing_count", ">", 0),
    "to_dispose": Domain("status", "in", ("reported", "retained", "cancelled")),
    "returnable": Domain("status", "not in", ("disposed", "returned", "cancelled", "expected", "collecting")),
}
# How many samples a list that the sample's rule narrows looks through.
NARROWED_POOL = 500

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_SAMPLE, name)
        for name in (
            "_mobile_detail",
            "_customer_visible",
            "_disposal_allowed",
            "returnable",
            "missing_count",
            "expected_sample_count",
            "received_count",
            "packaging_type_id",
            "condition",
            "condition_note",
            "receipt_notice",
            "awaiting_handover",
            "handover_notice",
            "handover_ids",
            "photo_ids",
            "test_ids",
            "retained_until",
            "disposal_note",
            "disposed_at",
            "disposed_by_id",
        )
    ),
    *((MODEL_TASK, name) for name in ("queue_name", "assignee_id")),
]


def latest_task(env):
    """The id of the latest task the person may read, taken before a change so that the tasks the change creates
    are told from it."""
    return env[MODEL_TASK].search([], order="id desc", limit=1).id or 0


def handed_on(env, latest):
    """What a change handed on, read back after it: each open task the system created since, among those the person
    may read, with whom it waits for, its assignee or else its queue. Nothing is inferred: a change that created no
    task the person reads gives none."""
    tasks = env[MODEL_TASK].search([("id", ">", latest), ("status", "in", ("open", "assigned"))], order="id")
    return [
        {
            "label": task.name,
            "who": task.assignee_id.name or task.queue_name or "",
            "record": {"model": MODEL_TASK, "id": task.id, "name": task.name},
        }
        for task in tasks[:LIST_LIMIT]
    ]


def visible(read):
    """What the person may read of a value; None when it is hidden from them."""
    try:
        return read()
    except AccessError:
        return None


def sample_of(env, arguments):
    return find_readable(env, MODEL_SAMPLE, arguments["sample_id"])


def request_code(sample):
    """The code of the sample's test request, for a person who reads the request."""
    return visible(lambda: sample.request_id._filtered_access("read").code) or None


def handovers(sample):
    """The sample's handovers to departments the person may read, with whether they may record the receipt."""
    return [
        {
            "id": handover.id,
            "department": handover.department_id.name,
            "status": selection_label(handover, "status", handover.status),
            "received_at": utc_time(handover.received_at),
            "received_by": visible(lambda handover=handover: handover.received_by_id.name) or "",
            "can_receive": handover.can_receive,
        }
        for handover in visible(lambda: sample.handover_ids.sorted("id")) or ()
    ]


def retention(sample):
    """Whether the sample is kept after testing, until when, how it is disposed of and what it can do now."""
    return {
        "kept_after_testing": sample.sample_type_id.is_retained,
        "retained_until": fields.Date.to_string(sample.retained_until) if sample.retained_until else False,
        "disposal_method": sample.disposal_note or "",
        "disposal_method_of_sample_type": sample.sample_type_id.disposal_method or "",
        "can_be_disposed_of_now": sample.status != "disposed" and sample._disposal_allowed(),
        "can_return_now": selection_label(sample, "returnable", sample.returnable),
        "disposed_at": utc_time(sample.disposed_at),
        "disposed_by": visible(lambda: sample.disposed_by_id.name) or "",
    }


def sample_detail(sample):
    """One sample as its form shows it to the person: where it is, what arrived of it, its handovers, its tests and
    its retention."""
    detail = sample._mobile_detail()
    tests = visible(lambda: sample.test_ids.sorted("id")) or sample.env[MODEL_SAMPLE_TEST]
    return {
        **{name: detail[name] for name in DETAIL_FIELDS},
        "test_request": request_code(sample),
        "received_at": utc_time(sample.received_at),
        "expected_samples": visible(lambda: sample.expected_sample_count),
        "received_samples": sample.received_count,
        "missing_samples": sample.missing_count,
        "packaging": visible(lambda: sample.packaging_type_id.name) or "",
        "container": sample.container_type or "",
        "form": sample.sample_form or "",
        "condition": selection_label(sample, "condition", sample.condition),
        "condition_note": sample.condition_note or "",
        "cannot_be_received_yet": sample.receipt_notice or "",
        "waiting_to_be_handed_over": sample.awaiting_handover,
        "delivering_to": sample.handover_notice or "",
        "handovers": handovers(sample),
        "photos": visible(lambda: len(sample.photo_ids)) if detail["customer"] is not None else None,
        "tests": [
            {
                "id": test.id,
                "parameter": test.parameter_id.display_name or "",
                "status": selection_label(test, "status", test.status),
            }
            for test in tests
        ],
        "retention": retention(sample),
    }


@assistant_operation(
    "sample.read",
    "Read one sample by its id: its status, sample type and physical state, what was expected, received and is "
    "missing, its packaging, condition and storage place, why it cannot be received yet, its handovers to "
    "departments, its tests, and its retention: kept or not, until when, its disposal method and whether it can be "
    "disposed of or returned now. The customer and the customer's name for it are given only to a person who reads "
    "every test request.",
    {
        "type": "object",
        "properties": {"sample_id": {"type": "integer", "description": "The sample's id, from record.find"}},
        "required": ["sample_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading a sample"),
    done_label=_lt("Read a sample"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE].browse(data["id"])],
)
def read_sample(env, arguments):
    return localized(env, sample_detail(sample_of(env, arguments)))


def narrowed(samples, wanted):
    """The samples the sample's own rule keeps: those that can be disposed of, or returned, now."""
    if wanted == "to_dispose":
        return samples.filtered(lambda sample: sample._disposal_allowed())
    if wanted == "returnable":
        return samples.filtered("returnable")
    return samples


def sample_row(sample, customer_visible):
    return {
        "id": sample.id,
        "code": sample.code or "",
        "status": selection_label(sample, "status", sample.status),
        "sample_type": sample.sample_type_id.display_name or "",
        "test_request": request_code(sample),
        "customer": (visible(lambda: sample.request_id.customer_id.display_name) or "") if customer_visible else None,
        "missing_samples": sample.missing_count,
        "storage_location": sample.storage_location or "",
        "delivering_to": sample.handover_notice or "",
        "retained_until": fields.Date.to_string(sample.retained_until) if sample.retained_until else False,
    }


@assistant_operation(
    "sample.list",
    "List the samples the person may read by where they are: expected, collecting, on hold, received and not yet in "
    "a department, in a department, short (physical samples still missing after a signed handover record), to "
    "dispose of now, or returnable now; optionally only those of one test request. Returns at most 50 with the "
    "count of all.",
    {
        "type": "object",
        "properties": {
            "list": {"type": "string", "enum": list(SAMPLE_LISTS)},
            "test_request_id": {"type": "integer", "description": "Only the samples of this test request"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many samples to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading samples"),
    done_label=_lt("Read samples"),
    records=lambda env, arguments, data: [listed(env, MODEL_SAMPLE, data["samples"])],
)
def list_samples(env, arguments):
    samples = env[MODEL_SAMPLE]
    wanted = arguments.get("list", "")
    domain = SAMPLE_LISTS.get(wanted, Domain.TRUE)
    if "test_request_id" in arguments:
        domain &= Domain("request_id", "=", arguments["test_request_id"])
    offset = arguments.get("offset", 0)
    if wanted in ("to_dispose", "returnable"):
        kept = narrowed(samples.search(domain, order="id desc", limit=NARROWED_POOL), wanted)
        found, count = kept[offset : offset + LIST_LIMIT], len(kept)
    else:
        found = samples.search(domain, order="id desc", offset=offset, limit=LIST_LIMIT)
        count = samples.search_count(domain)
    customer_visible = samples._customer_visible()
    return {"count": count, "samples": [sample_row(sample, customer_visible) for sample in found]}
