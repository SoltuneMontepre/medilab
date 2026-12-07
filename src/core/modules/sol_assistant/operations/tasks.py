"""The assistant's reads of tasks, answered by the same methods as Medilab Mobile's task routes."""

from datetime import timedelta

from odoo import fields
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_PERSON, MODEL_TASK
from odoo.addons.sol_laboratory.models.tasks.task_mobile import TASK_LISTS

# How far ahead a deadline counts as coming.
COMING_DAYS = 7

_lt = LazyTranslate(__name__)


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
    "List the person's own open or finished tasks, or the open tasks of the queues they can claim from, optionally "
    "only those overdue, due today or due in the coming 7 days. Returns at most 50 tasks with the count of all.",
    {
        "type": "object",
        "properties": {
            "list": {"type": "string", "enum": list(TASK_LISTS), "description": "open, finished or queue"},
            "due": {"type": "string", "enum": ["any", "overdue", "today", "coming"]},
            "offset": {"type": "integer", "minimum": 0, "description": "How many tasks to skip, for the next page"},
        },
        "required": ["list"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading your tasks"),
    records=lambda env, arguments, data: [listed(env, MODEL_TASK, data["tasks"])],
)
def list_tasks(env, arguments):
    tasks = env[MODEL_TASK]
    domain, order = TASK_LISTS[arguments["list"]]
    domain &= due_domain(env, arguments.get("due", "any"))
    found = tasks.search(domain, order=order, offset=arguments.get("offset", 0), limit=LIST_LIMIT)
    return {"count": tasks.search_count(domain), "tasks": found._mobile_values()}


@assistant_operation(
    "task.day",
    "The person's day as their Tasks app opens on it: counts of open, overdue, due today and finished tasks, the "
    "tasks to do next, those planned today and those they can claim.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    label=_lt("Reading your tasks"),
    records=lambda env, arguments, data: [
        listed(env, MODEL_TASK, data[name]) for name in ("next_up", "planned_today", "claimable")
    ],
)
def task_day(env, arguments):
    return env[MODEL_TASK]._mobile_day()


@assistant_operation(
    "task.read",
    "Read one task by its id: its note, steps, the document it opens and the actions the person may take on it.",
    {
        "type": "object",
        "properties": {"task_id": {"type": "integer"}},
        "required": ["task_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading your tasks"),
    records=lambda env, arguments, data: [env[MODEL_TASK].browse(data["id"])],
)
def read_task(env, arguments):
    return find_readable(env, MODEL_TASK, arguments["task_id"])._mobile_detail()


@assistant_operation(
    "task.assignees",
    "Find the people and departments whose name contains a text, to whom the person may give a task.",
    {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading your tasks"),
    records=lambda env, arguments, data: [
        listed(env, MODEL_PERSON, data["people"]),
        listed(env, MODEL_DEPARTMENT, data["departments"]),
    ],
)
def task_assignees(env, arguments):
    return env[MODEL_TASK]._mobile_assignees(arguments["query"])
