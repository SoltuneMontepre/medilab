"""The assistant's claiming, starting, finishing, cancelling and rescheduling of several tasks at once, each through
the same method as its one-task operation, so the person reads one card and one sentence that list the tasks."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.sample_tests import local_utc
from odoo.addons.sol_assistant.operations.task_changes import claimable, me
from odoo.addons.sol_assistant.operations.task_update import editable_task
from odoo.addons.sol_assistant.services.actions import REFUSALS, refusal_text
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.chips import chip_code
from odoo.addons.sol_assistant.services.parts.summaries import lines
from odoo.addons.sol_assistant.services.summaries import change, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

MANY_LIMIT = 20

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    (MODEL_TASK, name)
    for name in ("action_start", "action_done", "action_cancel", "update_drawer_task", "status", "deadline", "is_mine")
]

TASK_IDS = {
    "type": "array",
    "items": {"type": "integer"},
    "minItems": 1,
    "maxItems": MANY_LIMIT,
    "description": "The tasks' ids, at most 20",
}

MANY_ARGUMENTS = {
    "type": "object",
    "properties": {"task_ids": TASK_IDS},
    "required": ["task_ids"],
    "additionalProperties": False,
}

DEADLINE_ARGUMENTS = {
    "type": "object",
    "properties": {
        "task_ids": TASK_IDS,
        "deadline": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
    },
    "required": ["task_ids", "deadline"],
    "additionalProperties": False,
}


def label(task):
    """A task as its chip names it: the code of its document with what the task is about, or else its name."""
    return chip_code(task) or task.name or ""


def named_tasks(env, arguments):
    """The tasks named, among those the person may read, in the order they were named."""
    ids = list(dict.fromkeys(arguments["task_ids"]))
    if len(ids) > MANY_LIMIT:
        raise OperationRefused(env._("At most %s tasks are changed at once.", MANY_LIMIT))
    tasks = env[MODEL_TASK].search([("id", "in", ids)])
    if not tasks or len(tasks) != len(ids):
        raise OperationRefused(env._("A task named was not found among those you may read."))
    return tasks.sorted(lambda task: ids.index(task.id))


def all_mine(env, arguments):
    """Changing only the person's own tasks is their own work; changing anyone else's asks them first."""
    return TIER_WRITE if all(named_tasks(env, arguments).mapped("is_mine")) else TIER_CONFIRM


def status_lines(env, arguments, status):
    """Each task with its status before and after."""
    after = selection_label(env[MODEL_TASK], "status", status)
    shown = [
        {
            "state": "changed",
            "label": label(task),
            "changes": [change(env._("Status"), selection_label(task, "status", task.status), after)],
        }
        for task in named_tasks(env, arguments)
    ]
    return lines(None, shown)


def claim_lines(env, arguments):
    person = me(env).name
    assigned = selection_label(env[MODEL_TASK], "status", "assigned")
    shown = [
        {
            "state": "changed",
            "label": label(task),
            "changes": [
                change(env._("Assignee"), task.assignee_id.name, person),
                change(env._("Status"), selection_label(task, "status", task.status), assigned),
            ],
        }
        for task in named_tasks(env, arguments)
    ]
    return lines(None, shown)


def deadline_lines(env, arguments):
    due = spoken_time(env, local_utc(env, arguments["deadline"], env._("The deadline")))
    shown = [
        {
            "state": "changed",
            "label": label(task),
            "changes": [change(env._("Deadline"), task.deadline and spoken_time(env, task.deadline), due)],
        }
        for task in named_tasks(env, arguments)
    ]
    return lines(None, shown)


def each_task(env, arguments, make):
    """Makes the change on each task on its own: a refusal undoes only that task's change and is kept with its
    reason, while the others go on."""
    outcomes = []
    for task in named_tasks(env, arguments):
        record = {"model": MODEL_TASK, "id": task.id, "name": label(task)}
        try:
            with env.cr.savepoint():
                make(task)
            outcomes.append({"record": record, "done": True})
        except REFUSALS as refusal:
            outcomes.append({"record": record, "done": False, "refused": refusal_text(refusal)})
    return {
        "lines": outcomes,
        "done": sum(outcome["done"] for outcome in outcomes),
        "refused": sum(not outcome["done"] for outcome in outcomes),
    }


def the_tasks(env, arguments, data):
    """The tasks a change answers, with the people they are assigned to."""
    tasks = env[MODEL_TASK].browse([line["record"]["id"] for line in data["lines"]])
    return [tasks, tasks.assignee_id]


def made(data):
    return [line["record"]["name"] for line in data["lines"] if line["done"]]


def refused(data):
    return "; ".join(f"{line['record']['name']}: {line['refused']}" for line in data["lines"] if not line["done"])


def joined(*sentences):
    return " ".join(sentence for sentence in sentences if sentence)


def claimed_many(env, arguments, data):
    names = made(data)
    return joined(
        names
        and (
            env._("Tasks %s are now yours.", ", ".join(names))
            if len(names) > 1
            else env._("Task %s is now yours.", names[0])
        ),
        data["refused"] and env._("Not claimed: %s", refused(data)),
    )


def started_many(env, arguments, data):
    names = made(data)
    return joined(
        names
        and (
            env._("Tasks %s were started.", ", ".join(names))
            if len(names) > 1
            else env._("Task %s was started.", names[0])
        ),
        data["refused"] and env._("Not started: %s", refused(data)),
    )


def finished_many(env, arguments, data):
    names = made(data)
    return joined(
        names
        and (env._("Tasks %s are done.", ", ".join(names)) if len(names) > 1 else env._("Task %s is done.", names[0])),
        data["refused"] and env._("Not finished: %s", refused(data)),
    )


def cancelled_many(env, arguments, data):
    names = made(data)
    return joined(
        names
        and (
            env._("Tasks %s were cancelled.", ", ".join(names))
            if len(names) > 1
            else env._("Task %s was cancelled.", names[0])
        ),
        data["refused"] and env._("Not cancelled: %s", refused(data)),
    )


def rescheduled_many(env, arguments, data):
    names = made(data)
    when = data.get("deadline")
    return joined(
        names
        and (
            env._("Tasks %(tasks)s are now due %(when)s.", tasks=", ".join(names), when=when)
            if len(names) > 1
            else env._("Task %(task)s is now due %(when)s.", task=names[0], when=when)
        ),
        data["refused"] and env._("Not rescheduled: %s", refused(data)),
    )


@assistant_operation(
    "task.claim_many",
    "Claim several open tasks of queues the person belongs to at once: one card and one answer list them. Use it "
    "instead of task.claim whenever the person claims more than one task. Each task is claimed on its own, so one "
    "that MediLab refuses is told with its reason and the others are still claimed. At most 20 tasks.",
    MANY_ARGUMENTS,
    TIER_WRITE,
    category="tasks",
    summary=claim_lines,
    label=_lt("Claiming tasks"),
    done_label=_lt("Claimed tasks"),
    records=the_tasks,
    confirmation=claimed_many,
)
def claim_many(env, arguments):
    return each_task(env, arguments, lambda task: claimable(env, {"task_id": task.id}).action_claim())


@assistant_operation(
    "task.start_many",
    "Start several of the person's assigned tasks at once: one card and one answer list them. Use it instead of "
    "task.start whenever the person starts more than one task. Each task is started on its own, so one that MediLab "
    "refuses is told with its reason and the others still start. At most 20 tasks.",
    MANY_ARGUMENTS,
    TIER_WRITE,
    category="tasks",
    summary=lambda env, arguments: status_lines(env, arguments, "in_progress"),
    label=_lt("Starting tasks"),
    done_label=_lt("Started tasks"),
    records=the_tasks,
    confirmation=started_many,
)
def start_many(env, arguments):
    return each_task(env, arguments, lambda task: task.action_start())


@assistant_operation(
    "task.finish_many",
    "Mark several of the person's assigned or started tasks done at once: one card and one answer list them. Use it "
    "instead of task.finish whenever the person finishes more than one task. A task the system closes once its work "
    "is done is refused with its reason and the others are still done. At most 20 tasks.",
    MANY_ARGUMENTS,
    TIER_WRITE,
    category="tasks",
    summary=lambda env, arguments: status_lines(env, arguments, "done"),
    label=_lt("Finishing tasks"),
    done_label=_lt("Finished tasks"),
    records=the_tasks,
    confirmation=finished_many,
)
def finish_many(env, arguments):
    return each_task(env, arguments, lambda task: task.action_done())


@assistant_operation(
    "task.cancel_many",
    "Cancel several tasks that are not finished at once: one card and one answer list them. Use it instead of "
    "task.cancel whenever the person cancels more than one task. A task the system cancels with its work is refused "
    "with its reason and the others are still cancelled. At most 20 tasks.",
    MANY_ARGUMENTS,
    all_mine,
    category="tasks",
    summary=lambda env, arguments: status_lines(env, arguments, "cancelled"),
    label=_lt("Cancelling tasks"),
    done_label=_lt("Cancelled tasks"),
    records=the_tasks,
    confirmation=cancelled_many,
)
def cancel_many(env, arguments):
    return each_task(env, arguments, lambda task: task.action_cancel())


@assistant_operation(
    "task.reschedule_many",
    "Give several tasks the same deadline at once, such as moving all of today's tasks to tomorrow: one card and one "
    "answer list them. Use it instead of task.update whenever more than one task gets the same deadline. Only tasks "
    "the person may edit that are not finished or cancelled; one that MediLab refuses is told with its reason and "
    "the others still move. At most 20 tasks.",
    DEADLINE_ARGUMENTS,
    all_mine,
    category="tasks",
    summary=deadline_lines,
    label=_lt("Rescheduling tasks"),
    done_label=_lt("Rescheduled tasks"),
    records=the_tasks,
    confirmation=rescheduled_many,
)
def reschedule_many(env, arguments):
    deadline = local_utc(env, arguments["deadline"], env._("The deadline"))

    def reschedule(task):
        editable_task(env, {"task_id": task.id})
        env[MODEL_TASK].update_drawer_task(task.id, {"deadline": deadline})

    return {**each_task(env, arguments, reschedule), "deadline": spoken_time(env, deadline)}
