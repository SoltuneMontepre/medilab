"""The assistant's reads and changes of handover records: a draft started for a test request as its form starts it,
what was handed over of each sample recorded as Medilab Mobile records it at the site, and a signed record corrected
by a new one. The customer's signature is never taken here: it stays on the staff member's screen or phone."""

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_READ, TIER_WRITE
from odoo.addons.sol_assistant.operations.samples import CATEGORY
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.questions import choice
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_PACKAGING_TYPE,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.models.sample_collection.sample import CONDITIONS, PHYSICAL_STATES

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_HANDOVER_RECORD, name)
        for name in (
            "_mobile_detail",
            "signing_notice",
            "_record_at_site_from_phone",
            "_correction_refusal",
            "_correct",
            "sample_ids",
        )
    ),
    *(
        (MODEL_HANDOVER_RECORD_SAMPLE, name)
        for name in ("actual_count", "packaging_type_id", "condition", "condition_note", "physical_state")
    ),
    (MODEL_SAMPLE, "_awaits_handover"),
    (MODEL_TEST_REQUEST, "sample_ids"),
]

RECORD_ARGUMENT = {"type": "integer", "description": "The handover record's id, from handover_record.list"}


def record_of(env, arguments):
    return find_readable(env, MODEL_HANDOVER_RECORD, arguments["record_id"])


def the_record(env, arguments, data):
    return [env[MODEL_HANDOVER_RECORD].browse(data["id"])]


def record_detail(record):
    """The record as Medilab Mobile reads it, with why the customer may not sign it yet."""
    return {**record._mobile_detail(), "cannot_be_signed_yet": record.signing_notice or ""}


def unsigned_records(env, sample):
    """The draft handover records that list the sample, among those the person may read: the customer has not signed
    for it yet."""
    lines = env[MODEL_HANDOVER_RECORD_SAMPLE]
    if not lines._has_permission("read"):
        return env[MODEL_HANDOVER_RECORD]
    return lines.search([("sample_id", "=", sample.id), ("record_id.status", "=", "draft")]).record_id


def signed_count(env, sample):
    """The physical samples the customer signed for on the sample's latest signed handover record, among those the
    person may read; 0 when none is signed."""
    lines = env[MODEL_HANDOVER_RECORD_SAMPLE]
    if not lines._has_permission("read"):
        return 0
    signed = lines.search([("sample_id", "=", sample.id), ("record_id.status", "=", "signed")])
    return signed.sorted(lambda line: line.record_id.id)[-1:].actual_count


def sample_name(sample):
    """The sample as the person tells it apart from the others of its request: its code with, for a person who
    reads it, the customer's name for it, or else its sample type."""
    try:
        name = sample.customer_sample_name
    except AccessError:
        name = sample.sample_type_id.display_name
    return f"{sample.code} · {name}" if name else sample.code


def packaging_named(env, name):
    """The packaging type the person named, by its exact name; another name is refused with the names to choose
    from, so a packaging is never guessed."""
    types = env[MODEL_PACKAGING_TYPE].search([])
    wanted = (name or "").strip().casefold()
    found = types.filtered(lambda item: (item.name or "").strip().casefold() == wanted)
    if len(found) != 1:
        names = [name for name in types.mapped("name") if name]
        raise OperationRefused(
            env._("Ask the person which packaging the samples came in: %s.", ", ".join(names)),
            ask=choice(env._("Which packaging did the samples come in?"), names),
        )
    return found


@assistant_operation(
    "handover_record.read",
    "Read one handover record by its id: its test request, who handed the samples over and who took them, whether "
    "it is signed, each sample with the physical samples expected and handed over, its packaging, physical state, "
    "condition and note, and whether the person may record samples on it, have the customer sign it or correct it. "
    "The customer signs on the staff member's screen or phone, never here.",
    {
        "type": "object",
        "properties": {"record_id": RECORD_ARGUMENT},
        "required": ["record_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading a handover record"),
    done_label=_lt("Read a handover record"),
    records=lambda env, arguments, data: [
        *the_record(env, arguments, data),
        env[MODEL_SAMPLE].browse([line["sample_id"] for line in data["samples"]]),
    ],
)
def read_record(env, arguments):
    return record_detail(record_of(env, arguments))


def new_record(env, arguments):
    """The test request, the samples of it still to hand over and the values of the draft that lists them, as the
    record's form fills it in. Refused when the person may not create records, or another draft already lists them."""
    records = env[MODEL_HANDOVER_RECORD]
    if not (records._has_permission("create") and env[MODEL_HANDOVER_RECORD_SAMPLE]._has_permission("create")):
        raise OperationRefused(env._("You may not start a handover record."))
    request = find_readable(env, MODEL_TEST_REQUEST, arguments["test_request_id"])
    if not arguments["handed_over_by"].strip():
        raise OperationRefused(
            env._("Ask the person for the name of the customer's person who hands the samples over.")
        )
    drafts = records.search([("request_id", "=", request.id), ("status", "=", "draft"), ("sample_ids", "!=", False)])
    if drafts:
        raise OperationRefused(
            env._(
                "%(records)s, a draft of %(request)s, already lists its samples still to hand over: record them there.",
                records=", ".join(drafts.mapped("code")),
                request=request.code,
            )
        )
    values = {"request_id": request.id, "handed_over_by_name": arguments["handed_over_by"].strip()}
    samples = request.sample_ids.filtered(lambda sample: sample._awaits_handover(records))
    if not samples:
        raise OperationRefused(env._("No sample of %s is waiting to be handed over.", request.code))
    return request, samples, values


def create_summary(env, arguments):
    request, samples, values = new_record(env, arguments)
    return fields_summary(
        env[MODEL_HANDOVER_RECORD],
        [
            change(env._("Test request"), "", request.code),
            change(env._("Handed over by"), "", values["handed_over_by_name"]),
            change(env._("Taken by"), "", env[MODEL_PERSON]._current().name),
            change(env._("Samples to record"), "", ", ".join(code or "" for code in samples.mapped("code"))),
        ],
    )


@assistant_operation(
    "handover_record.create",
    "Start the draft handover record of a test request for the samples still to hand over, with the name of the "
    "customer's person who hands them over; the person is the staff member who takes them. Record each sample on it "
    "with handover_record.record_sample; the customer then signs it on the staff member's screen or phone.",
    {
        "type": "object",
        "properties": {
            "test_request_id": {"type": "integer", "description": "The test request's id, from record.find"},
            "handed_over_by": {
                "type": "string",
                "description": "The name of the customer's person, as the person gave it",
            },
        },
        "required": ["test_request_id", "handed_over_by"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    category=CATEGORY,
    summary=create_summary,
    label=_lt("Starting a handover record"),
    done_label=_lt("Started a handover record"),
    records=the_record,
    confirmation=lambda env, arguments, data: env._(
        "Handover record %(record)s was started for %(request)s; record what was handed over of each sample.",
        record=data["code"],
        request=data["request"],
    ),
)
def create_record(env, arguments):
    _request, samples, values = new_record(env, arguments)
    record = env[MODEL_HANDOVER_RECORD].create(
        {**values, "sample_ids": [Command.create({"sample_id": sample.id}) for sample in samples]}
    )
    return record_detail(record)


def recorded_sample(env, arguments):
    """The draft record, the sample of its request and what the person saw of it at the handover. The number of
    physical samples, the packaging and the condition are the person's; nothing is filled in for them."""
    record = record_of(env, arguments)
    if record.status != "draft":
        raise OperationRefused(
            env._("%s is signed; a signed handover record is corrected by a new record.", record.code)
        )
    lines = env[MODEL_HANDOVER_RECORD_SAMPLE]
    if not record._filtered_access("write") or not (lines._has_permission("create") and lines._has_permission("edit")):
        raise OperationRefused(env._("You may not record samples on handover record %s.", record.code))
    sample = find_readable(env, MODEL_SAMPLE, arguments["sample_id"])
    if sample.request_id != record.request_id:
        raise OperationRefused(
            env._(
                "%(sample)s is not a sample of the test request of %(record)s.", sample=sample.code, record=record.code
            )
        )
    if arguments["condition"] != "good" and not (arguments.get("condition_note") or "").strip():
        raise OperationRefused(env._("Ask the person why %s is not in good condition.", sample.code))
    values = {
        "actual_count": arguments["actual_count"],
        "packaging_type_id": packaging_named(env, arguments["packaging"]).id,
        "condition": arguments["condition"],
        "condition_note": arguments.get("condition_note") or False,
        "physical_state": arguments.get("physical_state") or False,
    }
    return record, sample, values


def record_sample_summary(env, arguments):
    record, sample, values = recorded_sample(env, arguments)
    line = record.sample_ids.filtered(lambda item: item.sample_id == sample)
    packaging = env[MODEL_PACKAGING_TYPE].browse(values["packaging_type_id"])
    return fields_summary(
        record,
        [
            change(env._("Sample"), "", sample_name(sample)),
            change(env._("Physical samples"), line.condition and str(line.actual_count), str(values["actual_count"])),
            change(env._("Packaging"), line.packaging_type_id.name, packaging.name),
            values["physical_state"]
            and change(
                env._("Physical state"),
                selection_label(line, "physical_state", line.physical_state),
                selection_label(lines_model(env), "physical_state", values["physical_state"]),
            ),
            change(
                env._("Condition"),
                selection_label(line, "condition", line.condition),
                selection_label(lines_model(env), "condition", values["condition"]),
            ),
            values["condition_note"] and change(env._("Condition note"), line.condition_note, values["condition_note"]),
        ],
    )


def lines_model(env):
    return env[MODEL_HANDOVER_RECORD_SAMPLE]


def sample_recorded(env, arguments, data):
    line = next(line for line in data["samples"] if line["sample_id"] == arguments["sample_id"])
    recorded = env._(
        "%(sample)s is recorded on %(record)s: %(count)s × %(packaging)s, %(condition)s.",
        sample=line["code"],
        record=data["code"],
        count=line["actual_count"],
        packaging=line["packaging_type"],
        condition=line["condition"],
    )
    return f"{recorded} {env._('Note: %s', line['condition_note'])}" if line["condition_note"] else recorded


@assistant_operation(
    "handover_record.record_sample",
    "Record on a draft handover record what was handed over of one sample of its test request: the number of "
    "physical samples, their packaging by its name, whether the sample is solid, liquid, gas or semi-solid, its "
    "condition (good, unusable or insufficient) and a note. The note is the record's only place for the person's "
    "own words on the sample: what is wrong with it, and how it differs from what was expected, such as another "
    "container or amount than the expected sampling names; it is required when the sample is not good. More or "
    "fewer physical samples than expected are recorded as they are: no test is added and no order changes. A "
    "handover record keeps no transport condition, such as a cold box: tell the person it is not recorded. Never "
    "fill in a value the person did not give, never leave out one they gave without saying so, and never ask again "
    "for one they gave: 3 bottles names the packaging. Match what the person said to a sample by the customer's name "
    "for it and its sample type on the record, never by the order of the samples; ask which sample is meant when "
    "that does not settle it. The sample is received only after the customer signed the record.",
    {
        "type": "object",
        "properties": {
            "record_id": RECORD_ARGUMENT,
            "sample_id": {
                "type": "integer",
                "description": "The id of the sample whose customer's name or type matches what the person said",
            },
            "actual_count": {"type": "integer", "minimum": 1, "description": "Physical samples handed over"},
            "packaging": {
                "type": "string",
                "description": "The packaging's name as the person said it, such as bottle",
            },
            "physical_state": {"type": "string", "enum": [state for state, _label in PHYSICAL_STATES]},
            "condition": {"type": "string", "enum": [condition for condition, _label in CONDITIONS]},
            "condition_note": {
                "type": "string",
                "description": "What is wrong with it or how it differs from what was expected, in the person's words",
            },
        },
        "required": ["record_id", "sample_id", "actual_count", "packaging", "condition"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    category=CATEGORY,
    summary=record_sample_summary,
    label=_lt("Recording a sample on a handover record"),
    done_label=_lt("Recorded a sample on a handover record"),
    records=lambda env, arguments, data: [
        *the_record(env, arguments, data),
        env[MODEL_SAMPLE].browse(arguments["sample_id"]),
    ],
    confirmation=sample_recorded,
)
def record_sample(env, arguments):
    record, sample, values = recorded_sample(env, arguments)
    record._record_at_site_from_phone(sample.id, values)
    return record_detail(record)


def correctable(env, arguments):
    """The signed record the person may correct now; refused as its form refuses it."""
    record = record_of(env, arguments)
    refusal = record._correction_refusal()
    if refusal:
        raise OperationRefused(refusal)
    return record


@assistant_operation(
    "handover_record.correct",
    "Correct a signed handover record whose samples are still on the person's started collection: a new draft "
    "record lists its samples with what it holds, to change with handover_record.record_sample; the signed record "
    "is kept. Once the customer signs the correction, it replaces the record for its samples.",
    {
        "type": "object",
        "properties": {"record_id": RECORD_ARGUMENT},
        "required": ["record_id"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    category=CATEGORY,
    summary=lambda env, arguments: fields_summary(
        correctable(env, arguments),
        [
            change(env._("Correction"), "", env._("A new draft record with the same samples")),
            change(
                env._("Samples"),
                "",
                ", ".join(line["code"] for line in correctable(env, arguments)._mobile_detail()["samples"]),
            ),
        ],
    ),
    label=_lt("Correcting a handover record"),
    done_label=_lt("Corrected a handover record"),
    records=the_record,
    confirmation=lambda env, arguments, data: env._(
        "%(record)s is the draft that corrects %(corrected)s; change what was wrong on it, then have the customer "
        "sign it.",
        record=data["code"],
        corrected=data["corrected_record"]["code"],
    ),
)
def correct_record(env, arguments):
    # The draft Correct opens: the one already waiting for the customer's signature, or a new one.
    return record_detail(correctable(env, arguments)._correct())
