"""The assistant's ending of a sample collection, through the Samples Arrived and Collection Failed dialogs of the
person's started collection task."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.samples import handed_on, latest_task
from odoo.addons.sol_assistant.operations.task_changes import task_of, the_task
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.summaries import with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_COLLECTION_FAILURE, MODEL_SAMPLE_ARRIVAL, MODEL_TASK

CATEGORY = "tasks"

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *((MODEL_TASK, name) for name in ("_is_collection_trip", "_signed_lines", "_trip_signed", "is_mine")),
    *(
        (MODEL_SAMPLE_ARRIVAL, name)
        for name in (
            "action_confirm",
            "receiving_line_ids.sample_id.code",
            "uncollected_sample_ids",
            "storage_location",
        )
    ),
    (MODEL_COLLECTION_FAILURE, "action_confirm"),
]

TASK_ARGUMENT = {"type": "integer", "description": "The collection task's id, from task.list"}


def started_collection(env, arguments):
    """The person's own collection task that is started, which only its assignee ends."""
    task = task_of(env, arguments)
    if not task.is_mine:
        raise OperationRefused(env._("Only the assignee of %s ends its collection.", task.name))
    if not task._is_collection_trip() or task.status != "in_progress":
        raise OperationRefused(env._("%s is not a started sample collection; start it when you leave.", task.name))
    return task


def arrived(env, arguments):
    """The started collection whose samples are back, with the dialog that says which it receives; refused while
    the customer has signed no handover record of the trip."""
    task = started_collection(env, arguments)
    if not task._signed_lines() and not task._trip_signed():
        raise OperationRefused(
            env._("Have the customer sign the handover record of %s before confirming the samples' arrival.", task.name)
        )
    return task, env[MODEL_SAMPLE_ARRIVAL].new({"task_id": task.id})


def arrival_summary(env, arguments):
    task, dialog = arrived(env, arguments)
    waiting = ", ".join(code or "" for code in dialog.uncollected_sample_ids.mapped("code"))
    summary = fields_summary(
        task,
        [
            change(
                env._("To receive"),
                "",
                ", ".join(code or "" for code in dialog.receiving_line_ids.sample_id.mapped("code")) or env._("None"),
            ),
            arguments.get("storage_location") and change(env._("Storage place"), "", arguments["storage_location"]),
            change(
                env._("Task"),
                selection_label(task, "status", task.status),
                selection_label(task, "status", "done"),
            ),
        ],
    )
    return with_warnings(summary, [env._("Still expected, for another collection: %s.", waiting)] if waiting else [])


@assistant_operation(
    "task.confirm_arrival",
    "Confirm that the samples of the person's started collection are back at the laboratory, as Samples Arrived "
    "does: the samples a signed handover record lists in good condition are received, with the storage place when "
    "named, and the collection ends. Refused while the customer has not signed the trip's handover record.",
    {
        "type": "object",
        "properties": {
            "task_id": TASK_ARGUMENT,
            "storage_location": {"type": "string", "description": "Where the samples are stored, when named"},
        },
        "required": ["task_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=arrival_summary,
    label=_lt("Confirming the samples' arrival"),
    done_label=_lt("Confirmed the samples' arrival"),
    records=the_task,
    confirmation=lambda env, arguments, data: env._(
        "The samples of %s are received at the laboratory and the collection is done.", data["name"]
    ),
)
def confirm_arrival(env, arguments):
    task, _dialog = arrived(env, arguments)
    latest = latest_task(env)
    env[MODEL_SAMPLE_ARRIVAL].create(
        {"task_id": task.id, "storage_location": arguments.get("storage_location") or False}
    ).action_confirm()
    return {**task._mobile_detail(), "next": handed_on(env, latest)}


def failed(env, arguments):
    """The started collection on which the customer handed nothing over, with the person's reason."""
    task = started_collection(env, arguments)
    if task._trip_signed():
        raise OperationRefused(
            env._("The customer signed a handover record of %s: confirm the samples' arrival instead.", task.name)
        )
    if not arguments["reason"].strip():
        raise OperationRefused(env._("Ask the person why nothing was collected."))
    return task


def failure_summary(env, arguments):
    task = failed(env, arguments)
    summary = fields_summary(
        task,
        [
            change(
                env._("Task"),
                selection_label(task, "status", task.status),
                selection_label(task, "status", "cancelled"),
            ),
            change(env._("Reason"), "", arguments["reason"]),
        ],
    )
    text = env._(
        "Its samples go back to expected, its draft handover record is deleted and the order's salesperson is told."
    )
    return with_warnings(summary, [{"text": text, "acknowledge": True}])


@assistant_operation(
    "task.collection_failed",
    "Record that the person's started collection failed because the customer handed nothing over, with the reason, "
    "as Collection Failed does: the samples go back to expected, the trip's draft handover record is deleted, the "
    "task is cancelled and the salesperson is told. Refused once the customer signed a record of the trip.",
    {
        "type": "object",
        "properties": {
            "task_id": TASK_ARGUMENT,
            "reason": {"type": "string", "description": "Why nothing was collected, as the person said"},
        },
        "required": ["task_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=failure_summary,
    label=_lt("Recording a failed collection"),
    done_label=_lt("Recorded a failed collection"),
    records=the_task,
    confirmation=lambda env, arguments, data: env._(
        "The collection %s is recorded as failed; its samples are expected again.", data["name"]
    ),
)
def collection_failed(env, arguments):
    task = failed(env, arguments)
    env[MODEL_COLLECTION_FAILURE].create({"task_id": task.id, "reason": arguments["reason"]}).action_confirm()
    return task._mobile_detail()
