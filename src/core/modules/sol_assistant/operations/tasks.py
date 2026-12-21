"""The assistant's reads of tasks, answered by the same methods as Medilab Mobile's task routes."""

from datetime import timedelta

from odoo import fields
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts.chips import chip_code
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.models.tasks.task_mobile import TASK_LISTS

# How far ahead a deadline counts as coming.
COMING_DAYS = 7
# How many days after today a deadline still counts as urgent, with every overdue one.
URGENT_DAYS = 1

_lt = LazyTranslate(__name__)


# What the model is told with every task, so that a task nobody holds is never taken for the person's.
OWNERSHIP_NOTE = (
    "called is how to name each task to the person: the code of its document with what the task is about, since the "
    "tasks of one sample share its code. "
    "assigned_to says who holds each task: you, a person's name, or nobody while it waits in a queue. A task assigned "
    "to nobody is not the person's until they claim it; you_may_claim says whether they may."
)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_TASK, name)
        for name in (
            "is_mine",
            "assignee_id",
            "queue_name",
            "in_my_queue",
            "deadline",
            "_today_bounds",
            "_mobile_values",
            "_mobile_day",
            "_mobile_detail",
        )
    ),
]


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
            "called": chip_code(tasks[row["id"]]) or row.get("name") or "",
            "assigned_to": held_by(tasks[row["id"]], row.get("assignee")),
            "is_yours": tasks[row["id"]].is_mine,
            "you_may_claim": tasks[row["id"]].in_my_queue,
        }
        for row in rows
    ]


def due_domain(env, due):
    """The tasks whose deadline is past, today, in the coming days or by the end of tomorrow, in the person's day."""
    if due == "any":
        return Domain.TRUE
    now = fields.Datetime.now()
    day_start, day_end = env[MODEL_TASK]._today_bounds()
    if due == "overdue":
        return Domain("deadline", "<", now)
    if due == "urgent":
        return Domain("deadline", "<", day_end + timedelta(days=URGENT_DAYS))
    if due == "today":
        return Domain("deadline", ">=", day_start) & Domain("deadline", "<", day_end)
    return Domain("deadline", ">=", now) & Domain("deadline", "<", day_end + timedelta(days=COMING_DAYS))


# The order of the lists of tasks: nearest deadline first, and finished tasks latest done first.
LIST_ORDERS = {"open": "deadline, id", "finished": "done_at desc, id desc", "queue": "deadline, id"}

# The list that answers "what is waiting": the person's own open tasks and, apart, those they may claim.
WAITING = "waiting"


def task_page(env, name, due, offset):
    """A page of one of the lists of tasks, with the count of all in it."""
    tasks = env[MODEL_TASK]
    domain = TASK_LISTS[name] & due_domain(env, due)
    found = tasks.search(domain, order=LIST_ORDERS[name], offset=offset, limit=LIST_LIMIT)
    return tasks.search_count(domain), with_ownership(env, found._mobile_values())


@assistant_operation(
    "task.list",
    "List tasks, nearest deadline first, optionally only those overdue, due today, due in the coming 7 days or urgent: overdue or due by the end of tomorrow. A task's priority is how near its deadline is, so to prioritize the person's tasks list them with urgent and say the overdue ones first. waiting, the list when none "
    "is named, answers what is waiting or in the queue: the person's own open tasks in yours and, apart, the open "
    "tasks assigned to nobody that they may claim from their queues, such as a new sample collection, in claimable. "
    "open, finished and queue give one of these alone. Each task says who it is assigned to: you, a person, or nobody while it waits in a queue; a "
    "task assigned to nobody is not the person's until they claim it. Returns at most 50 tasks of a list with the "
    "count of all.",
    {
        "type": "object",
        "properties": {
            "list": {
                "type": "string",
                "enum": [WAITING, *TASK_LISTS],
                "description": "waiting (own open tasks and those to claim), open, finished or queue",
            },
            "due": {"type": "string", "enum": ["any", "overdue", "today", "coming", "urgent"]},
            "offset": {"type": "integer", "minimum": 0, "description": "How many tasks to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="tasks",
    label=_lt("Reading your tasks"),
    done_label=_lt("Read your tasks"),
    records=lambda env, arguments, data: [
        listed(env, MODEL_TASK, data[name]) for name in ("tasks", "yours", "claimable") if name in data
    ],
)
def list_tasks(env, arguments):
    name = arguments.get("list", WAITING)
    due, offset = arguments.get("due", "any"), arguments.get("offset", 0)
    if name != WAITING:
        count, tasks = task_page(env, name, due, offset)
        return {"count": count, "tasks": tasks, "ownership": OWNERSHIP_NOTE}
    yours_count, yours = task_page(env, "open", due, offset)
    claimable_count, claimable = task_page(env, "queue", due, offset)
    return {
        "yours_count": yours_count,
        "yours": yours,
        "claimable_count": claimable_count,
        "claimable": claimable,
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
