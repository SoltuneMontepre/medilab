"""The assistant's handing over of samples to the departments that test them and a department's receipt, through
the Hand Over to a Department dialog and the handover's Receive button. Scanning a label stays on its screen and on
Medilab Mobile: a lab code typed here is not a receipt."""

from odoo.fields import Command, Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.operations.samples import CATEGORY, visible
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts.summaries import with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
)
from odoo.addons.sol_laboratory.models.sample_collection.sample_handover import HANDOVER_STATUSES

LIST_STATUSES = ("delivering", "received")

_lt = LazyTranslate(__name__)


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


@assistant_operation(
    "sample_handover.list",
    "List the handovers of samples to departments the person may read, those still delivering by default: the "
    "sample, the department, whether it received the sample, when and by whom, and whether the person may record "
    "the receipt. Optionally only those to the person's own department or to one department.",
    {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": list(LIST_STATUSES)},
            "my_department": {"type": "boolean", "description": "Only the handovers to the person's department"},
            "department_id": {"type": "integer", "description": "Only the handovers to this department"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading handovers to departments"),
    done_label=_lt("Read handovers to departments"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE].browse([row["sample_id"] for row in data["handovers"]])],
)
def list_handovers(env, arguments):
    handovers = env[MODEL_SAMPLE_HANDOVER]
    domain = Domain("status", "=", arguments.get("status", "delivering"))
    if arguments.get("my_department"):
        domain &= Domain("department_id", "=", env[MODEL_PERSON]._current().department_id.id)
    if "department_id" in arguments:
        domain &= Domain("department_id", "=", arguments["department_id"])
    found = handovers.search(domain, limit=LIST_LIMIT)
    return localized(
        env, {"count": handovers.search_count(domain), "handovers": [handover_row(handover) for handover in found]}
    )


def handing_over(env, arguments):
    """The samples and the department of a handover, as the Hand Over to a Department dialog offers them: only a
    department that tests every sample, the only one when none is named. Refused as the dialog refuses it: a person
    who may not hand samples over, a sample without its label or not received, a department that tests none of it or
    has it already."""
    handovers = env[MODEL_SAMPLE_HANDOVER]
    if not handovers._has_permission("create"):
        raise OperationRefused(env._("You may not hand samples over to a department."))
    samples = env[MODEL_SAMPLE].search([("id", "in", arguments["sample_ids"])])
    if not samples or len(samples) != len(set(arguments["sample_ids"])):
        raise OperationRefused(env._("A sample named was not found among those you may read."))
    offered = env[MODEL_DEPARTMENT_HANDOVER].new({"sample_ids": [Command.set(samples.ids)]}).department_ids
    if "department_id" in arguments:
        department = offered.filtered(lambda item: item.id == arguments["department_id"])
    else:
        department = offered if len(offered) == 1 else offered.browse()
    if not department:
        raise OperationRefused(
            env._(
                "Ask the person which department takes them: %s.",
                ", ".join(offered.mapped("name")) or env._("no department tests all of these samples"),
            )
        )
    for sample in samples:
        if sample.status not in HANDOVER_STATUSES:
            raise OperationRefused(
                env._("%s is not received yet; only a received sample is handed over to a department.", sample.code)
            )
        handovers._check_handover(sample, department)
    return samples, department


def hand_over_summary(env, arguments):
    samples, department = handing_over(env, arguments)
    return fields_summary(
        samples if len(samples) == 1 else samples.browse(),
        [
            change(env._("Samples"), "", ", ".join(code or "" for code in samples.mapped("code"))),
            change(env._("Handed over to"), "", department.name),
        ],
    )


@assistant_operation(
    "sample.hand_over",
    "Hand labelled, received samples over to a department that tests them, as Hand Over to a Department does: one "
    "handover each, delivering until the department records its receipt. A sample two departments test is handed "
    "over once to each. Name the department when several test the samples.",
    {
        "type": "object",
        "properties": {
            "sample_ids": {"type": "array", "items": {"type": "integer"}, "description": "The samples' ids"},
            "department_id": {"type": "integer", "description": "The department's id, from record.find"},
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
        env[MODEL_SAMPLE].browse(data["sample_ids"]),
        env[MODEL_DEPARTMENT].browse(data["department_id"]),
    ],
    confirmation=lambda env, arguments, data: env._(
        "%(samples)s handed over to %(department)s; it is delivering until the department records its receipt.",
        samples=", ".join(data["samples"]),
        department=data["department"],
    ),
)
def hand_over(env, arguments):
    samples, department = handing_over(env, arguments)
    env[MODEL_DEPARTMENT_HANDOVER].create(
        {"sample_ids": [Command.set(samples.ids)], "department_id": department.id}
    ).action_confirm()
    return {
        "sample_ids": samples.ids,
        "samples": [code or "" for code in samples.mapped("code")],
        "department_id": department.id,
        "department": department.name,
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
    handover.action_receive()
    return localized(env, handover_row(handover))
