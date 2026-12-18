"""The assistant's receipt of samples at the laboratory, through the methods the sample form's buttons call: a sample
received in good condition, rejected as unusable or put on hold as insufficient, more of a sample on hold received,
and a sample asked for again by the head of a department that tests it. The number of physical samples, the
packaging, the condition and the storage place are the person's, never filled in for them."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.handover_records import (
    packaging_named,
    sample_name,
    signed_count,
    unsigned_records,
)
from odoo.addons.sol_assistant.operations.samples import (
    CATEGORY,
    handed_on,
    latest_task,
    sample_detail,
    sample_of,
)
from odoo.addons.sol_assistant.services.actions import REFUSALS, refusal_text
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.summaries import lines, with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE
from odoo.addons.sol_laboratory.models.sample_collection.sample import PHYSICAL_STATES, RECEIPT_STATUS

GOOD = "good"
UNUSABLE = "unusable"
INSUFFICIENT = "insufficient"

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_SAMPLE, name)
        for name in (
            "action_receive",
            "action_receive_more",
            "action_request_recollection",
            "_has_intake_only_access",
            "receipt_notice",
            "can_collect_again",
            "physical_state",
            "container_type",
            "sample_form",
            "_received_text",
        )
    ),
]

ARRIVAL_PROPERTIES = {
    "sample_id": {"type": "integer", "description": "The sample's id, from record.find or sample.list"},
    "count": {
        "type": "integer",
        "minimum": 1,
        "description": "The number of physical samples that arrived, as the person or the sample's signed handover "
        "record says; never 1 by default",
    },
    "packaging": {
        "type": "string",
        "description": "The packaging's name as the person said it, such as bottle for 3 bottles; never ask again "
        "for a packaging the person named",
    },
    "physical_state": {
        "type": "string",
        "enum": [state for state, _label in PHYSICAL_STATES],
        "description": "Whether it is solid, liquid, gas or semi-solid, when the sample does not say yet",
    },
    "container": {
        "type": "string",
        "description": "The container it actually came in, such as 500 mL PET bottle, when the person names it; "
        "name it also when it differs from the container the request expected",
    },
    "form": {"type": "string", "description": "The form it came in, such as whole bottle, when the person names it"},
    "storage_location": {"type": "string", "description": "Where it is stored, such as Fridge 2, shelf B"},
    "condition_note": {"type": "string", "description": "What is wrong with the sample"},
}
ARRIVAL_ARGUMENTS = {
    "type": "object",
    "properties": ARRIVAL_PROPERTIES,
    "required": ["sample_id", "count", "packaging"],
    "additionalProperties": False,
}


def the_sample(env, arguments, data):
    return [env[MODEL_SAMPLE].browse(data["id"])]


def may_record_arrival(env, sample):
    """Refuse a person who may neither edit samples nor record their intake, as the sample's form does."""
    if not (sample._has_permission("edit") or sample._has_intake_only_access()):
        raise OperationRefused(env._("You may not record the arrival of %s.", sample.code))


def arrival(env, arguments, condition):
    """The expected sample, the packaging and the physical state of an arrival in the condition given, refused as
    the sample's Receive button refuses it: a request not confirmed yet, a sample that is not expected, no physical
    state, no reason for an unusable one."""
    sample = sample_of(env, arguments)
    may_record_arrival(env, sample)
    if sample.receipt_notice:
        raise OperationRefused(sample.receipt_notice)
    if sample.status != "expected":
        raise OperationRefused(
            env._(
                "%(sample)s is %(status)s; only an expected sample is received.",
                sample=sample.code,
                status=selection_label(sample, "status", sample.status),
            )
        )
    state = arguments.get("physical_state") or sample.physical_state
    if not state:
        raise OperationRefused(env._("Ask the person whether %s is solid, liquid, gas or semi-solid.", sample.code))
    if condition == UNUSABLE and not (arguments.get("condition_note") or "").strip():
        raise OperationRefused(env._("Ask the person why %s cannot be tested.", sample.code))
    return sample, packaging_named(env, arguments["packaging"]), state


# The form's intake fields of an expected sample that the receipt itself does not write, by their argument.
INTAKE_ARGUMENTS = {"physical_state": "physical_state", "container": "container_type", "form": "sample_form"}


def intake(sample, arguments, state):
    """What the arrival says of the sample that it does not hold yet: its physical state, its container and its
    form."""
    given = {**arguments, "physical_state": state}
    values = {field: (given.get(name) or "").strip() for name, field in INTAKE_ARGUMENTS.items()}
    return {field: value for field, value in values.items() if value and value != sample[field]}


def intake_changes(env, sample, arguments):
    """The container and the form the arrival gives, against what the sample holds."""
    values = intake(sample, arguments, sample.physical_state)
    return [
        "container_type" in values and change(env._("Container"), sample.container_type, values["container_type"]),
        "sample_form" in values and change(env._("Form"), sample.sample_form, values["sample_form"]),
    ]


def unsigned_warning(env, sample):
    """The warning of a sample whose handover record the customer has not signed yet, to acknowledge before its
    receipt; nothing when it is on no draft record."""
    records = unsigned_records(env, sample)
    if not records:
        return []
    text = env._(
        "%(sample)s is on handover record %(records)s, which the customer has not signed yet.",
        sample=sample.code,
        records=", ".join(records.mapped("code")),
    )
    return [{"text": text, "acknowledge": True}]


def count_warning(env, sample, count):
    """The warning of an arrival whose number of physical samples is not the one the customer signed for on the
    sample's latest handover record; nothing when they agree or no record is signed."""
    signed = signed_count(env, sample)
    if not signed or signed == count:
        return []
    return [
        env._(
            "The customer signed for %(signed)s physical samples of %(sample)s, not %(count)s.",
            signed=signed,
            sample=sample.code,
            count=count,
        )
    ]


def arrival_summary(env, arguments, condition, warning=None):
    sample, packaging, state = arrival(env, arguments, condition)
    summary = fields_summary(
        sample,
        [
            change(
                env._("Status"),
                selection_label(sample, "status", sample.status),
                selection_label(sample, "status", RECEIPT_STATUS[condition]),
            ),
            change(env._("Physical samples"), "", f"{arguments['count']} × {packaging.name}"),
            state != sample.physical_state
            and change(env._("Physical state"), "", selection_label(sample, "physical_state", state)),
            *intake_changes(env, sample, arguments),
            change(env._("Condition"), "", selection_label(sample, "condition", condition)),
            arguments.get("condition_note") and change(env._("Condition note"), "", arguments["condition_note"]),
            arguments.get("storage_location") and change(env._("Storage place"), "", arguments["storage_location"]),
        ],
    )
    warnings = [
        *unsigned_warning(env, sample),
        *count_warning(env, sample, arguments["count"]),
        *([warning] if warning else []),
    ]
    return with_warnings(summary, warnings)


def record_arrival(env, arguments, condition):
    sample, packaging, state = arrival(env, arguments, condition)
    latest = latest_task(env)
    values = intake(sample, arguments, state)
    if values:
        # The form's intake fields, which the person fills in before Receive.
        sample.write(values)
    sample.action_receive(
        arguments["count"],
        packaging,
        condition,
        arguments.get("condition_note") or None,
        arguments.get("storage_location") or None,
    )
    return localized(env, {**sample_detail(sample), "next": handed_on(env, latest)})


@assistant_operation(
    "sample.receive",
    "Receive an expected sample that arrived in good condition into the central store: the number of physical "
    "samples, their packaging by its name and, when named, the container and form it actually came in and where it "
    "is stored. A container other than the one the request expected is recorded as the container it came in. "
    "MediLab keeps no transport condition, such as a cold box: tell the person it is not recorded. A sample "
    "being handed over on a handover record is received after the customer signed that record: while the record is "
    "a draft, record the sample on it and do not propose its receipt. MediLab refuses a sample of a test "
    "request that is not confirmed yet, with its reason.",
    ARRIVAL_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=lambda env, arguments: arrival_summary(env, arguments, GOOD),
    label=_lt("Receiving a sample"),
    done_label=_lt("Received a sample"),
    records=the_sample,
    confirmation=lambda env, arguments, data: env._("%s is received at the laboratory.", data["code"]),
)
def receive_sample(env, arguments):
    return record_arrival(env, arguments, GOOD)


@assistant_operation(
    "sample.reject",
    "Reject an expected sample that arrived unusable, with why it cannot be tested: it is not received, its tests "
    "are cancelled and it gets no testing task.",
    {**ARRIVAL_ARGUMENTS, "required": ["sample_id", "count", "packaging", "condition_note"]},
    TIER_CONFIRM,
    category=CATEGORY,
    summary=lambda env, arguments: arrival_summary(
        env,
        arguments,
        UNUSABLE,
        {"text": env._("Its tests are cancelled and it gets no testing task."), "acknowledge": True},
    ),
    label=_lt("Rejecting a sample"),
    done_label=_lt("Rejected a sample"),
    records=the_sample,
    confirmation=lambda env, arguments, data: env._(
        "%s is rejected as unusable; its tests are cancelled.", data["code"]
    ),
)
def reject_sample(env, arguments):
    return record_arrival(env, arguments, UNUSABLE)


@assistant_operation(
    "sample.put_on_hold",
    "Put an expected sample that arrived insufficient on hold: it is not received, and the heads of the departments "
    "that test it are told, so one of them asks for more.",
    ARRIVAL_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=lambda env, arguments: arrival_summary(
        env, arguments, INSUFFICIENT, env._("The heads of the departments that test it are told.")
    ),
    label=_lt("Putting a sample on hold"),
    done_label=_lt("Put a sample on hold"),
    records=the_sample,
    confirmation=lambda env, arguments, data: env._(
        "%s is on hold as insufficient; the heads of its departments are told.", data["code"]
    ),
)
def hold_sample(env, arguments):
    return record_arrival(env, arguments, INSUFFICIENT)


MANY_LIMIT = 20
ARRIVALS_ARGUMENTS = {
    "type": "object",
    "properties": {
        "samples": {
            "type": "array",
            "maxItems": MANY_LIMIT,
            "description": "Each sample that arrived in good condition, at most 20",
            "items": {
                "type": "object",
                "properties": {
                    name: ARRIVAL_PROPERTIES[name]
                    for name in (
                        "sample_id",
                        "count",
                        "packaging",
                        "physical_state",
                        "container",
                        "form",
                        "storage_location",
                    )
                },
                "required": ["sample_id", "count", "packaging"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["samples"],
    "additionalProperties": False,
}


def arrivals(env, arguments):
    """The arrivals named, each a sample with what came of it, at most MANY_LIMIT, each sample once."""
    items = arguments["samples"]
    wrong = [
        item for item in items if not isinstance(item, dict) or not {"sample_id", "count", "packaging"} <= set(item)
    ]
    if not items or wrong:
        raise OperationRefused(env._("Give each sample with its id, its number of physical samples and its packaging."))
    if len(items) > MANY_LIMIT:
        raise OperationRefused(env._("At most %s samples are received at once.", MANY_LIMIT))
    if len({item["sample_id"] for item in items}) != len(items):
        raise OperationRefused(env._("A sample is named twice."))
    return items


def arrivals_summary(env, arguments):
    """One line per sample that can be received, and a warning for each that cannot, with the reason; refused when
    none can."""
    shown, refused, unsigned = [], [], []
    items = arrivals(env, arguments)
    stated = {item["sample_id"] for item in items if item.get("physical_state")}
    stateless = (
        env[MODEL_SAMPLE]
        .search([("id", "in", [item["sample_id"] for item in items])])
        .filtered(lambda sample: sample.status == "expected" and not sample.physical_state and sample.id not in stated)
    )
    if stateless:
        # A value the person has yet to give is asked for, never shown as a sample MediLab refuses.
        raise OperationRefused(
            env._(
                "Ask the person whether %s is solid, liquid, gas or semi-solid.",
                ", ".join(code or "" for code in stateless.mapped("code")),
            )
        )
    for item in items:
        try:
            sample, packaging, _state = arrival(env, item, GOOD)
        except REFUSALS as refusal:
            refused.append(refusal_text(refusal))
            continue
        changes = [
            change(
                env._("Status"),
                selection_label(sample, "status", sample.status),
                selection_label(sample, "status", RECEIPT_STATUS[GOOD]),
            ),
            change(env._("Physical samples"), "", f"{item['count']} × {packaging.name}"),
            *intake_changes(env, sample, item),
            item.get("storage_location") and change(env._("Storage place"), "", item["storage_location"]),
        ]
        shown.append({"state": "changed", "label": sample_name(sample), "changes": changes})
        unsigned += [*unsigned_warning(env, sample), *count_warning(env, sample, item["count"])]
    if not shown:
        raise OperationRefused(" ".join(refused))
    summary = lines(None, shown, [change(env._("Samples to receive"), "", str(len(shown)))])
    return with_warnings(summary, [*unsigned, *refused])


@assistant_operation(
    "sample.receive_many",
    "Receive several expected samples that arrived in good condition at once, at most 20: for each its number of "
    "physical samples, its packaging by its name and, when named, where it is stored. Each sample is received on "
    "its own: one that MediLab refuses is told with its reason and the others are still received.",
    ARRIVALS_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=arrivals_summary,
    label=_lt("Receiving samples"),
    done_label=_lt("Received samples"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE].browse([line["record"]["id"] for line in data["lines"]])],
    confirmation=lambda env, arguments, data: env._(
        "%(done)s of %(all)s samples are received at the laboratory.", done=data["done"], all=len(data["lines"])
    ),
)
def receive_samples(env, arguments):
    latest = latest_task(env)
    outcomes = []
    for item in arrivals(env, arguments):
        record = {"model": MODEL_SAMPLE, "id": item["sample_id"], "name": ""}
        try:
            # Each sample on its own: a refusal undoes only that sample's receipt.
            with env.cr.savepoint():
                record["name"] = record_arrival(env, item, GOOD)["code"]
            outcomes.append({"record": record, "done": True})
        except REFUSALS as refusal:
            outcomes.append({"record": record, "done": False, "refused": refusal_text(refusal)})
    return {
        "lines": outcomes,
        "done": sum(outcome["done"] for outcome in outcomes),
        "refused": sum(not outcome["done"] for outcome in outcomes),
        "next": handed_on(env, latest),
    }


def more_of(env, arguments):
    """The sample on hold and the packaging of what arrived of it now."""
    sample = sample_of(env, arguments)
    may_record_arrival(env, sample)
    if sample.receipt_notice:
        raise OperationRefused(sample.receipt_notice)
    if sample.status != "on_hold":
        raise OperationRefused(env._("%s is not on hold; only a sample on hold receives more sample.", sample.code))
    return sample, packaging_named(env, arguments["packaging"])


def more_summary(env, arguments):
    sample, packaging = more_of(env, arguments)
    return fields_summary(
        sample,
        [
            change(
                env._("Status"),
                selection_label(sample, "status", sample.status),
                selection_label(sample, "status", "received"),
            ),
            change(env._("Physical samples"), sample._received_text(), f"{arguments['count']} × {packaging.name}"),
            arguments.get("storage_location")
            and change(env._("Storage place"), sample.storage_location, arguments["storage_location"]),
        ],
    )


@assistant_operation(
    "sample.receive_more",
    "Receive more of a sample on hold, once enough of it arrived: the number of physical samples it has now, their "
    "packaging and, when named, where it is stored. The sample is received and its collection task is done.",
    {
        "type": "object",
        "properties": {
            name: ARRIVAL_PROPERTIES[name] for name in ("sample_id", "count", "packaging", "storage_location")
        },
        "required": ["sample_id", "count", "packaging"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=more_summary,
    label=_lt("Receiving more of a sample"),
    done_label=_lt("Received more of a sample"),
    records=the_sample,
    confirmation=lambda env, arguments, data: env._(
        "%s is received at the laboratory; it is no longer on hold.", data["code"]
    ),
)
def receive_more(env, arguments):
    sample, packaging = more_of(env, arguments)
    latest = latest_task(env)
    if "storage_location" in arguments:
        sample.action_receive_more(arguments["count"], packaging, arguments["storage_location"])
    else:
        sample.action_receive_more(arguments["count"], packaging)
    return localized(env, {**sample_detail(sample), "next": handed_on(env, latest)})


def collectable_again(env, arguments):
    """The sample the person may ask for again: the head of a department that tests it, while it is on hold and not
    asked for yet, or received after a failed delivery to a subcontractor."""
    sample = sample_of(env, arguments)
    if not sample.can_collect_again:
        raise OperationRefused(
            env._(
                "Only the head of a department that tests %s asks for it again, while it is on hold and not asked "
                "for yet, or after its delivery to a subcontractor failed.",
                sample.code,
            )
        )
    return sample


def recollection_summary(env, arguments):
    sample = collectable_again(env, arguments)
    return fields_summary(
        sample,
        [
            change(
                env._("Status"),
                selection_label(sample, "status", sample.status),
                selection_label(sample, "status", "on_hold"),
            ),
            change(env._("Collection"), "", env._("A collection task for sample delivery staff")),
        ],
    )


@assistant_operation(
    "sample.request_recollection",
    "Ask for a sample to be collected again, as the head of a department that tests it: an insufficient sample on "
    "hold, or a received one whose delivery to a subcontractor failed. It keeps its lab code and tests, waits on "
    "hold, and a collection task goes to the queue of sample delivery staff.",
    {
        "type": "object",
        "properties": {"sample_id": ARRIVAL_PROPERTIES["sample_id"]},
        "required": ["sample_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=recollection_summary,
    label=_lt("Asking for a sample again"),
    done_label=_lt("Asked for a sample again"),
    records=the_sample,
    confirmation=lambda env, arguments, data: env._(
        "%s is asked for again; its collection task waits for sample delivery staff.", data["code"]
    ),
)
def request_recollection(env, arguments):
    sample = collectable_again(env, arguments)
    latest = latest_task(env)
    sample.action_request_recollection()
    return localized(env, {**sample_detail(sample), "next": handed_on(env, latest)})
