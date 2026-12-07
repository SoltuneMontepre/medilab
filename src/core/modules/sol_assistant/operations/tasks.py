"""The assistant's reads of tasks, answered by the same methods as Medilab Mobile's task routes."""

from datetime import timedelta

from odoo import fields
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.models.tasks.task_mobile import TASK_LISTS

# How far ahead a deadline counts as coming.
COMING_DAYS = 7

_lt = LazyTranslate(__name__)


# What the model is told with every task, so that a task nobody holds is never taken for the person's.
OWNERSHIP_NOTE = (
    "assigned_to says who holds each task: you, a person's name, or nobody while it waits in a queue. A task assigned "
    "to nobody is not the person's until they claim it; you_may_claim says whether they may."
)


def held_by(task, name):
    """Who holds the task, said outright: the person themself, another person by name, or nobody while it waits in
    its queue."""
    if task.is_mine:
        return "you"
    if task.assignee_id:
        return name or "another person"
    return f"nobody: open in the queue of {task.queue_name}" if task.queue_name else "nobody"


def with_ownership(env, rows):
    """The rows of tasks with who holds each stated in place of the bare assignee, whether it is the person's and
    whether they may claim it."""
    tasks = {task.id: task for task in env[MODEL_TASK].browse([row["id"] for row in rows])}
    return [
        {
            **{key: value for key, value in row.items() if key != "assignee"},
            "assigned_to": held_by(tasks[row["id"]], row.get("assignee")),
            "is_yours": tasks[row["id"]].is_mine,
            "you_may_claim": tasks[row["id"]].in_my_queue,
        }
        for row in rows
    ]


def due_domain(env, due):
    """The tasks whose deadline is past, today or in the coming days, in the person's day."""
    if due == "any":
        return Domain.TRUE
    now = fields.Datetime.now()
    day_start, day_end = env[MODEL_TASK]._today_bounds()
    if due == "overdue":
        return Domain("deadline", "<", now)
    if due == "today":
        return Domain("deadline", ">=", day_start) & Domain("deadline", "<", day_end)
    return Domain("deadline", ">=", now) & Domain("deadline", "<", day_end + timedelta(days=COMING_DAYS))


@assistant_operation(
    "task.list",
    "List the person's own open or finished tasks, or their queue: the open tasks nobody has claimed in the queues "
    "they can claim from, such as a new sample collection. What waits for the person is their open tasks and their "
    "queue. Optionally only those overdue, due today or due in the coming 7 days. Each task says who it is assigned "
    "to: you, a person, or nobody while it waits in a queue; a task assigned to nobody is not the person's until they "
    "claim it. Returns at most 50 tasks with the count of all.",
    {
        "type": "object",
        "properties": {
            "list": {
                "type": "string",
                "enum": list(TASK_LISTS),
                "description": "open or finished: the person's own; queue: those nobody has claimed",
            },
            "due": {"type": "string", "enum": ["any", "overdue", "today", "coming"]},
            "offset": {"type": "integer", "minimum": 0, "description": "How many tasks to skip, for the next page"},
        },
        "required": ["list"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="tasks",
    label=_lt("Reading your tasks"),
    done_label=_lt("Read your tasks"),
    records=lambda env, arguments, data: [listed(env, MODEL_TASK, data["tasks"])],
)
def list_tasks(env, arguments):
    tasks = env[MODEL_TASK]
    domain, order = TASK_LISTS[arguments["list"]]
    domain &= due_domain(env, arguments.get("due", "any"))
    found = tasks.search(domain, order=order, offset=arguments.get("offset", 0), limit=LIST_LIMIT)
    return {
        "count": tasks.search_count(domain),
        "tasks": with_ownership(env, found._mobile_values()),
        "ownership": OWNERSHIP_NOTE,
    }


@assistant_operation(
    "task.day",
    "The person's day as their Tasks app opens on it: counts of open, overdue, due today and finished tasks, the "
    "tasks to do next, those planned today and those they can claim. Each task says who it is assigned to; one "
    "they can claim is assigned to nobody and is not theirs until they claim it.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    category="today",
    label=_lt("Reading your tasks"),
    done_label=_lt("Read your tasks"),
    records=lambda env, arguments, data: [
        listed(env, MODEL_TASK, data[name]) for name in ("next_up", "planned_today", "claimable")
    ],
)
def task_day(env, arguments):
    day = env[MODEL_TASK]._mobile_day()
    lists = {name: with_ownership(env, day[name]) for name in ("next_up", "planned_today", "claimable")}
    return {**day, **lists, "ownership": OWNERSHIP_NOTE}


@assistant_operation(
    "task.read",
    "Read one task by its id: who it is assigned to (you, a person, or nobody while it waits in a queue), whether "
    "the person may claim it, its note, steps, the document it opens and the actions the person may take on it. Read "
    "a task before saying whose it is: a task found by its name says nothing of that.",
    {
        "type": "object",
        "properties": {"task_id": {"type": "integer"}},
        "required": ["task_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="tasks",
    label=_lt("Reading your tasks"),
    done_label=_lt("Read your tasks"),
    records=lambda env, arguments, data: [env[MODEL_TASK].browse(data["id"])],
)
def read_task(env, arguments):
    detail = find_readable(env, MODEL_TASK, arguments["task_id"])._mobile_detail()
    return {**with_ownership(env, [detail])[0], "ownership": OWNERSHIP_NOTE}
