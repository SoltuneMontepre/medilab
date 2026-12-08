"""The assistant's handing over of samples to the departments that test them and a department's receipt, through
the Hand Over to a Department dialog and the handover's Receive button. Scanning a label stays on its screen and on
Medilab Mobile: a lab code typed here is not a receipt."""

from odoo.fields import Command
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.handover_records import sample_name
from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.operations.samples import CATEGORY, handed_on, latest_task, visible
from odoo.addons.sol_assistant.services.actions import REFUSALS, refusal_text
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts.summaries import lines, with_warnings
from odoo.addons.sol_assistant.services.questions import choice
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
)
from odoo.addons.sol_laboratory.models.sample_collection.sample_handover import HANDOVER_STATUSES

MANY_LIMIT = 20

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_SAMPLE_HANDOVER, name)
        for name in ("_check_handover", "action_receive", "can_receive", "received_at", "received_by_id")
    ),
    *((MODEL_DEPARTMENT_HANDOVER, name) for name in ("action_confirm", "department_ids", "sample_ids")),
]


def handover_row(handover):
    """A handover as its list shows it, with whether the person may record its receipt."""
    return {
        "id": handover.id,
        "sample_id": handover.sample_id.id,
        "sample": handover.sample_id.code or "",
        "department": handover.department_id.name or "",
        "status": selection_label(handover, "status", handover.status),
        "received_at": utc_time(handover.received_at),
        "received_by": visible(lambda: handover.received_by_id.name) or "",
        "can_receive": handover.can_receive,
    }


def handing_over(env, arguments):
    """The samples and the department of a handover, as the Hand Over to a Department dialog offers them: only a
    department that tests every sample, the only one when none is named. Refused as the dialog refuses it: a person
    who may not hand samples over, a sample without its label or not received, a department that tests none of it or
    has it already."""
    handovers = env[MODEL_SAMPLE_HANDOVER]
    if not handovers._has_permission("create"):
        raise OperationRefused(env._("You may not hand samples over to a department."))
    if len(arguments["sample_ids"]) > MANY_LIMIT:
        raise OperationRefused(env._("At most %s samples are handed over at once.", MANY_LIMIT))
    samples = env[MODEL_SAMPLE].search([("id", "in", arguments["sample_ids"])])
    if not samples or len(samples) != len(set(arguments["sample_ids"])):
        raise OperationRefused(env._("A sample named was not found among those you may read."))
    # The dialog is not saved, so it offers the departments as new records: theirs are the saved ones behind them.
    offered = env[MODEL_DEPARTMENT_HANDOVER].new({"sample_ids": [Command.set(samples.ids)]}).department_ids._origin
    if not offered:
        raise OperationRefused(
            env._("No department tests all of these samples: hand over those of each department on their own.")
        )
    named = (arguments.get("department") or "").strip()
    if not named:
        department = offered if len(offered) == 1 else offered.browse()
    else:
        department = offered.filtered(lambda item: named.casefold() in department_names(item))
        if not department:
            raise OperationRefused(
                env._(
                    "%(named)s does not test all of these samples. The departments that do: %(offered)s.",
                    named=named,
                    offered=", ".join(offered.mapped("name")),
                )
            )
    if len(department) != 1:
        raise OperationRefused(
            env._("Ask the person which department takes them: %s.", ", ".join(offered.mapped("name"))),
            ask=choice(env._("Which department takes the samples?"), offered.mapped("name")),
        )
    return samples, department


def department_names(department):
    """The department's name as the person reads it and in English, to match a name the person gave."""
    return {(name or "").strip().casefold() for name in (department.name, department.with_context(lang="en_US").name)}


def handover_refusal(env, sample, department):
    """Why the sample cannot be handed over to the department now, as the dialog refuses it; None when it can."""
    if sample.status not in HANDOVER_STATUSES:
        return env._("%s is not received yet; only a received sample is handed over to a department.", sample.code)
    try:
        env[MODEL_SAMPLE_HANDOVER]._check_handover(sample, department)
    except REFUSALS as refusal:
        return refusal_text(refusal)
    return None


def hand_over_summary(env, arguments):
    """One line per sample that can be handed over, and a warning for each that cannot, with the reason; refused
    when none can."""
    samples, department = handing_over(env, arguments)
    shown, refused = [], []
    for sample in samples:
        refusal = handover_refusal(env, sample, department)
        if refusal:
            refused.append(refusal)
        else:
            shown.append(
                {
                    "state": "changed",
                    "label": sample_name(sample),
                    "changes": [change(env._("Handed over to"), "", department.name)],
                }
            )
    if not shown:
        raise OperationRefused(" ".join(refused))
    summary = lines(None, shown, [change(env._("Handed over to"), "", department.name)])
    return with_warnings(summary, refused)


@assistant_operation(
    "sample.hand_over",
    "Hand labelled, received samples over to a department that tests them, as Hand Over to a Department does: one "
    "handover each, delivering until the department records its receipt. A sample two departments test is handed "
    "over once to each, in a call of its own. Give the department by its name, as the person or the sample's "
    "tests say it; without one, the only department that tests all the samples takes them. At most 20 samples at once; each is "
    "handed over on its own, so one that MediLab refuses is told with its reason and the others still go.",
    {
        "type": "object",
        "properties": {
            "sample_ids": {
                "type": "array",
                "items": {"type": "integer"},
                "maxItems": MANY_LIMIT,
                "description": "The samples' ids, at most 20",
            },
            "department": {"type": "string", "description": "The department's name, such as Chemistry"},
        },
        "required": ["sample_ids"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=hand_over_summary,
    label=_lt("Handing samples over to a department"),
    done_label=_lt("Handed samples over to a department"),
    records=lambda env, arguments, data: [
        env[MODEL_SAMPLE].browse([line["record"]["id"] for line in data["lines"]]),
        env[MODEL_DEPARTMENT].browse(data["department_id"]),
    ],
    confirmation=lambda env, arguments, data: env._(
        "%(done)s of %(all)s samples handed over to %(department)s; they are delivering until it records its receipt.",
        done=data["done"],
        all=len(data["lines"]),
        department=data["department"],
    ),
)
def hand_over(env, arguments):
    samples, department = handing_over(env, arguments)
    latest = latest_task(env)
    outcomes = []
    for sample in samples:
        record = {"model": MODEL_SAMPLE, "id": sample.id, "name": sample.code or ""}
        try:
            # Each sample on its own, through the dialog's own call: a refusal undoes only that handover.
            with env.cr.savepoint():
                env[MODEL_DEPARTMENT_HANDOVER].create(
                    {"sample_ids": [Command.set(sample.ids)], "department_id": department.id}
                ).action_confirm()
            outcomes.append({"record": record, "done": True})
        except REFUSALS as refusal:
            outcomes.append({"record": record, "done": False, "refused": refusal_text(refusal)})
    return {
        "department_id": department.id,
        "department": department.name,
        "lines": outcomes,
        "done": sum(outcome["done"] for outcome in outcomes),
        "refused": sum(not outcome["done"] for outcome in outcomes),
        "next": handed_on(env, latest),
    }


def receivable(env, arguments):
    """The handover whose receipt the person records: one still delivering to their own department."""
    handover = find_readable(env, MODEL_SAMPLE_HANDOVER, arguments["handover_id"])
    if handover.status != "delivering":
        raise OperationRefused(
            env._(
                "%(department)s already received %(sample)s.",
                department=handover.department_id.name,
                sample=handover.sample_id.code,
            )
        )
    if not handover.can_receive:
        raise OperationRefused(
            env._(
                "Only a person of %(department)s records that it received %(sample)s.",
                department=handover.department_id.name,
                sample=handover.sample_id.code,
            )
        )
    return handover


def receipt_summary(env, arguments):
    handover = receivable(env, arguments)
    summary = fields_summary(
        handover.sample_id,
        [
            change(env._("Received by"), "", handover.department_id.name),
            change(
                env._("Handover"),
                selection_label(handover, "status", handover.status),
                selection_label(handover, "status", "received"),
            ),
        ],
    )
    return with_warnings(summary, [env._("The department's testing tasks for it go to its queue.")])


@assistant_operation(
    "sample.receive_in_department",
    "Record that the person's department received a sample handed over to it, as Receive on the handover does: its "
    "testing tasks go to the department's queue. Name the handover by its id, from sample_handover.list or "
    "sample.read; only a person of that department records it.",
    {
        "type": "object",
        "properties": {"handover_id": {"type": "integer", "description": "The handover's id"}},
        "required": ["handover_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=receipt_summary,
    label=_lt("Recording a department's receipt"),
    done_label=_lt("Recorded a department's receipt"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE].browse(data["sample_id"])],
    confirmation=lambda env, arguments, data: env._(
        "%(department)s received %(sample)s; its testing tasks are in the department's queue.",
        department=data["department"],
        sample=data["sample"],
    ),
)
def receive_in_department(env, arguments):
    handover = receivable(env, arguments)
    latest = latest_task(env)
    handover.action_receive()
    return localized(env, {**handover_row(handover), "next": handed_on(env, latest)})
