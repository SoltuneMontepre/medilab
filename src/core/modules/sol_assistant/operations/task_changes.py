"""The assistant's changes to tasks, made by the same methods as the task form's buttons and Medilab Mobile's task
routes. A change to the person's own work is a write; one that gives work to someone else asks them first."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_TASK

_lt = LazyTranslate(__name__)

TASK_ARGUMENTS = {
    "type": "object",
    "properties": {"task_id": {"type": "integer", "description": "The task's id"}},
    "required": ["task_id"],
    "additionalProperties": False,
}

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_TASK, name)
        for name in (
            "status",
            "is_mine",
            "assignee_id",
            "in_my_queue",
            "_mobile_values",
            "_mobile_detail",
            "action_claim",
            "action_start",
            "action_done",
            "action_cancel",
        )
    ),
    (MODEL_PERSON, "_current"),
]


def task_of(env, arguments):
    return find_readable(env, MODEL_TASK, arguments["task_id"])


def me(env):
    return env[MODEL_PERSON]._current()


def status_change(env, arguments, status):
    task = task_of(env, arguments)
    label = env._("Status")
    return fields_summary(
        task, [change(label, selection_label(task, "status", task.status), selection_label(task, "status", status))]
    )


def claimable(env, arguments):
    """The open task the person claims, answered from the record: one already theirs, held by someone else, no
    longer open or waiting in a queue they do not belong to is refused with which it is."""
    task = task_of(env, arguments)
    if task.is_mine:
        raise OperationRefused(env._("Task %s is already yours; there is nothing to claim.", task.name))
    if task.assignee_id:
        raise OperationRefused(
            env._(
                "Task %(task)s is already assigned to %(person)s.",
                task=task.name,
                person=task._mobile_values()[0]["assignee"],
            )
        )
    if task.status != "open":
        raise OperationRefused(
            env._(
                "Task %(task)s is %(status)s, so it cannot be claimed.",
                task=task.name,
                status=selection_label(task, "status", task.status),
            )
        )
    if not task.in_my_queue:
        raise OperationRefused(env._("Task %s waits in a queue you do not belong to.", task.name))
    return task


def claim_summary(env, arguments):
    task = claimable(env, arguments)
    return fields_summary(
        task,
        [
            change(env._("Assignee"), task.assignee_id.name, me(env).name),
            change(
                env._("Status"),
                selection_label(task, "status", task.status),
                selection_label(task, "status", "assigned"),
            ),
        ],
    )


def detail(env, arguments):
    """The task as it is after the change."""
    return task_of(env, arguments)._mobile_detail()


def the_task(env, arguments, data):
    """The task a change answers, with the person it is assigned to."""
    task = env[MODEL_TASK].browse(data["id"])
    return [task, task.assignee_id]


def changed_task(env, data):
    """The task a change answers, read back as the person."""
    return env[MODEL_TASK].browse(data["id"])


@assistant_operation(
    "task.claim",
    "Claim an open task of a queue the person belongs to, so it becomes theirs. Call it whenever the person asks "
    "to claim or take a task, also when you believe it is already theirs: MediLab answers from the record whether it "
    "is claimed now, already theirs or held by someone else.",
    TASK_ARGUMENTS,
    TIER_WRITE,
    category="tasks",
    summary=claim_summary,
    label=_lt("Claiming a task"),
    done_label=_lt("Claimed a task"),
    records=the_task,
    confirmation=lambda env, arguments, data: env._("Task %s is now yours.", changed_task(env, data).name),
)
def claim_task(env, arguments):
    claimable(env, arguments).action_claim()
    return detail(env, arguments)


@assistant_operation(
    "task.start",
    "Start one of the person's assigned tasks.",
    TASK_ARGUMENTS,
    TIER_WRITE,
    category="tasks",
    summary=lambda env, arguments: status_change(env, arguments, "in_progress"),
    label=_lt("Starting a task"),
    done_label=_lt("Started a task"),
    records=the_task,
    confirmation=lambda env, arguments, data: env._("Task %s was started.", changed_task(env, data).name),
)
def start_task(env, arguments):
    task_of(env, arguments).action_start()
    return detail(env, arguments)


@assistant_operation(
    "task.finish",
    "Mark one of the person's assigned or started tasks done. A task the system closes once its work is done cannot.",
    TASK_ARGUMENTS,
    TIER_WRITE,
    category="tasks",
    summary=lambda env, arguments: status_change(env, arguments, "done"),
    label=_lt("Finishing a task"),
    done_label=_lt("Finished a task"),
    records=the_task,
    confirmation=lambda env, arguments, data: env._("Task %s is done.", changed_task(env, data).name),
)
def finish_task(env, arguments):
    task_of(env, arguments).action_done()
    return detail(env, arguments)


@assistant_operation(
    "task.cancel",
    "Cancel a task that is not finished. A task the system cancels with its work cannot.",
    TASK_ARGUMENTS,
    lambda env, arguments: TIER_WRITE if task_of(env, arguments).is_mine else TIER_CONFIRM,
    category="tasks",
    summary=lambda env, arguments: status_change(env, arguments, "cancelled"),
    label=_lt("Cancelling a task"),
    done_label=_lt("Cancelled a task"),
    records=the_task,
    confirmation=lambda env, arguments, data: env._("Task %s was cancelled.", changed_task(env, data).name),
)
def cancel_task(env, arguments):
    task_of(env, arguments).action_cancel()
    return detail(env, arguments)
