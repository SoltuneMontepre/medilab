"""The assistant's assigning of several tasks to one person at once, each through the same checks as the task form's
assign wizard, so the person reads one card and one sentence that list the tasks."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.task_assignment import assignee_of
from odoo.addons.sol_assistant.operations.task_changes import me
from odoo.addons.sol_assistant.services.actions import REFUSALS, refusal_text
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.chips import chip_code
from odoo.addons.sol_assistant.services.parts.summaries import lines
from odoo.addons.sol_assistant.services.summaries import change
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

MANY_LIMIT = 20

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [(MODEL_TASK, name) for name in ("_assign_from_phone", "_assignable_people", "assignee_id")]


def label(task):
    """A task as its chip names it: the code of its document with what the task is about, or else its name."""
    return chip_code(task) or task.name or ""


def assigning(env, arguments):
    """The tasks named, among those the person may read, and the person they go to."""
    ids = list(dict.fromkeys(arguments["task_ids"]))
    if len(ids) > MANY_LIMIT:
        raise OperationRefused(env._("At most %s tasks are assigned at once.", MANY_LIMIT))
    tasks = env[MODEL_TASK].search([("id", "in", ids)])
    if not tasks or len(tasks) != len(ids):
        raise OperationRefused(env._("A task named was not found among those you may read."))
    assignee = assignee_of(env, arguments)
    if not assignee:
        raise OperationRefused(env._("Say who takes the tasks."))
    return tasks.sorted(lambda task: ids.index(task.id)), assignee


def assign_many_tier(env, arguments):
    """Taking unassigned tasks for oneself is the person's own work; giving tasks to anyone else asks them first."""
    tasks, assignee = assigning(env, arguments)
    return TIER_WRITE if assignee == me(env) and not tasks.assignee_id else TIER_CONFIRM


def assign_many_summary(env, arguments):
    tasks, assignee = assigning(env, arguments)
    shown = [
        {
            "state": "changed",
            "label": label(task),
            "changes": [change(env._("Assignee"), task.assignee_id.name, assignee.name)],
        }
        for task in tasks
    ]
    reason = arguments.get("reason")
    return lines(
        None, shown, [change(env._("Assignee"), "", assignee.name), reason and change(env._("Reason"), "", reason)]
    )


def assigned_many(env, arguments, data):
    """The tasks that went to the person, in one sentence, and each one MediLab refused with its reason."""
    given = [line["record"]["name"] for line in data["lines"] if line["done"]]
    refused = [f"{line['record']['name']}: {line['refused']}" for line in data["lines"] if not line["done"]]
    sentences = []
    if given:
        sentences.append(
            env._("Tasks %(tasks)s were given to %(to)s.", tasks=", ".join(given), to=data["assignee"])
            if len(given) > 1
            else env._("Task %(task)s was given to %(to)s.", task=given[0], to=data["assignee"])
        )
    if refused:
        sentences.append(env._("Not assigned: %s", "; ".join(refused)))
    return " ".join(sentences)


@assistant_operation(
    "task.assign_many",
    "Assign several tasks to one person at once, such as two test tasks of a sample: one card and one answer list "
    "them. Use it instead of task.assign whenever more than one task goes to the same person. Each task is assigned "
    "on its own through the task's assign checks, so one that MediLab refuses is told with its reason and the others "
    "still go. At most 20 tasks. Find the person with record.find of an assignee first.",
    {
        "type": "object",
        "properties": {
            "task_ids": {
                "type": "array",
                "items": {"type": "integer"},
                "minItems": 1,
                "maxItems": MANY_LIMIT,
                "description": "The tasks' ids, at most 20",
            },
            "assignee_id": {"type": "integer", "description": "The person's id, from record.find of an assignee"},
            "reason": {"type": "string", "description": "Why the tasks move, which a task that moves away asks for"},
        },
        "required": ["task_ids", "assignee_id"],
        "additionalProperties": False,
    },
    assign_many_tier,
    category="tasks",
    summary=assign_many_summary,
    label=_lt("Assigning tasks"),
    done_label=_lt("Assigned tasks"),
    records=lambda env, arguments, data: [
        env[MODEL_TASK].browse([line["record"]["id"] for line in data["lines"]]),
        env[MODEL_TASK].browse([line["record"]["id"] for line in data["lines"]]).assignee_id,
    ],
    confirmation=assigned_many,
)
def assign_many(env, arguments):
    tasks, assignee = assigning(env, arguments)
    values = {"assignee_id": assignee.id, **({"reason": arguments["reason"]} if arguments.get("reason") else {})}
    outcomes = []
    for task in tasks:
        record = {"model": MODEL_TASK, "id": task.id, "name": label(task)}
        try:
            # Each task on its own: a refusal undoes only that task's assignment.
            with env.cr.savepoint():
                task._assign_from_phone(values)
            outcomes.append({"record": record, "done": True})
        except REFUSALS as refusal:
            outcomes.append({"record": record, "done": False, "refused": refusal_text(refusal)})
    return {
        "assignee": assignee.name,
        "lines": outcomes,
        "done": sum(outcome["done"] for outcome in outcomes),
        "refused": sum(not outcome["done"] for outcome in outcomes),
    }
