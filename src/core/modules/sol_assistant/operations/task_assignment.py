"""The assistant's assigning and creating of tasks, through the same checks as the task form's assign wizard and
Medilab Mobile's routes. Taking work for oneself is a write; giving it to someone else asks the person first."""

from datetime import datetime
from zoneinfo import ZoneInfo

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.task_changes import changed_task, detail, me, task_of, the_task
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.chips import chip_code
from odoo.addons.sol_assistant.services.summaries import change, fields_summary
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_TASK

_lt = LazyTranslate(__name__)

ASSIGN_ARGUMENTS = {
    "type": "object",
    "properties": {
        "task_id": {"type": "integer", "description": "The task's id"},
        "assignee_id": {"type": "integer", "description": "The person's id, from record.find of an assignee"},
        "department_id": {
            "type": "integer",
            "description": "The department's id, from record.find of an assignee, to give the task to its queue",
        },
        "reason": {"type": "string", "description": "Why the task moves, which a task that moves away asks for"},
    },
    "required": ["task_id"],
    "additionalProperties": False,
}

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_TASK, name)
        for name in (
            "assignee_id",
            "department_id",
            "deadline",
            "note",
            "_assignable_people",
            "_assignable_departments",
            "_assign_from_phone",
            "_create_by_hand",
            "_mobile_detail",
        )
    ),
    (MODEL_PERSON, "department_id"),
]


def assignee_of(env, arguments):
    """The person named, among those the person may give a task to; another is not found."""
    if not arguments.get("assignee_id"):
        return env[MODEL_PERSON]
    assignee = env[MODEL_TASK]._assignable_people([("id", "=", arguments["assignee_id"])])
    if not assignee:
        raise OperationRefused(env._("No person %s was found.", arguments["assignee_id"]))
    return assignee


def department_of(env, arguments):
    """The department named, among those the person may give a task to; another is not found."""
    department = env[MODEL_TASK]._assignable_departments([("id", "=", arguments["department_id"])])
    if not department:
        raise OperationRefused(env._("No department %s was found.", arguments["department_id"]))
    return department


def targets(env, arguments):
    """Whom the task goes to: the person named and the department, the one named or else the person's."""
    task = task_of(env, arguments)
    assignee = assignee_of(env, arguments)
    if "department_id" in arguments:
        return assignee, department_of(env, arguments)
    return assignee, assignee.department_id or task.department_id


def assign_tier(env, arguments):
    """Taking an unassigned task for oneself is the person's own work; giving it to anyone else asks them first."""
    task = task_of(env, arguments)
    own = assignee_of(env, arguments) == me(env) and not task.assignee_id and "department_id" not in arguments
    return TIER_WRITE if own else TIER_CONFIRM


def assign_summary(env, arguments):
    task = task_of(env, arguments)
    assignee, department = targets(env, arguments)
    return fields_summary(
        task,
        [
            change(env._("Assignee"), task.assignee_id.name, assignee.name),
            department != task.department_id and change(env._("Department"), task.department_id.name, department.name),
            arguments.get("reason") and change(env._("Reason"), "", arguments["reason"]),
        ],
    )


def assigned(env, arguments, data):
    """Whom the task went to, as MediLab holds it now."""
    task = changed_task(env, data)
    to = task.assignee_id.name or task.department_id.name
    return env._("Task %(task)s was given to %(to)s.", task=chip_code(task) or task.name, to=to)


def created(env, arguments, data):
    """The task created, for whom and when it is due, as MediLab holds it now."""
    task = changed_task(env, data)
    if not task.deadline:
        return env._("Task %(task)s was created for %(person)s.", task=task.name, person=task.assignee_id.name)
    when = spoken_time(env, task.deadline)
    if task.assignee_id == me(env):
        return env._("Task %(task)s was created for you, due %(when)s.", task=task.name, when=when)
    return env._(
        "Task %(task)s was created for %(person)s, due %(when)s.",
        task=task.name,
        person=task.assignee_id.name,
        when=when,
    )


@assistant_operation(
    "task.assign",
    "Assign or reassign a task to a person, or give it to a department's queue, with the reason a task that moves "
    "away asks for. Find the person or department with record.find first. For several tasks to one person, use "
    "task.assign_many, never this once for each.",
    ASSIGN_ARGUMENTS,
    assign_tier,
    category="tasks",
    summary=assign_summary,
    label=_lt("Assigning a task"),
    done_label=_lt("Assigned a task"),
    records=lambda env, arguments, data: [
        *the_task(env, arguments, data),
        env[MODEL_TASK].browse(data["id"]).department_id,
    ],
    confirmation=assigned,
)
def assign_task(env, arguments):
    targets(env, arguments)
    values = {key: arguments[key] for key in ("assignee_id", "department_id", "reason") if key in arguments}
    task_of(env, arguments)._assign_from_phone(values)
    return detail(env, arguments)


CREATE_ARGUMENTS = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "What is to be done"},
        "assignee_id": {
            "type": "integer",
            "description": "The person's id, from record.find of an assignee; the person themself when left out",
        },
        "deadline": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
        "note": {"type": "string"},
    },
    "required": ["name", "deadline"],
    "additionalProperties": False,
}


def creating_for(env, arguments):
    """Whom a new task is for: the person named, or the person themself."""
    return assignee_of(env, arguments) if arguments.get("assignee_id") else me(env)


def deadline_of(env, arguments):
    """The deadline in UTC, given in the person's time zone."""
    try:
        local = datetime.strptime(arguments["deadline"], "%Y-%m-%d %H:%M")
    except ValueError as error:
        raise OperationRefused(env._("The deadline must be written as YYYY-MM-DD HH:MM.")) from error
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return local.replace(tzinfo=zone).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def create_summary(env, arguments):
    deadline_of(env, arguments)
    return fields_summary(
        env[MODEL_TASK],
        [
            change(env._("Task"), "", arguments["name"]),
            change(env._("Assignee"), "", creating_for(env, arguments).name),
            change(env._("Deadline"), "", arguments["deadline"]),
            arguments.get("note") and change(env._("Note"), "", arguments["note"]),
        ],
    )


@assistant_operation(
    "task.create",
    "Create a general task with a deadline, for the person themself or for another person found with record.find.",
    CREATE_ARGUMENTS,
    lambda env, arguments: TIER_WRITE if creating_for(env, arguments) == me(env) else TIER_CONFIRM,
    category="tasks",
    summary=create_summary,
    label=_lt("Creating a task"),
    done_label=_lt("Created a task"),
    records=the_task,
    confirmation=created,
)
def create_task(env, arguments):
    task = env[MODEL_TASK]._create_by_hand(
        {
            "name": arguments["name"],
            "note": arguments.get("note"),
            "assignee_id": creating_for(env, arguments).id,
            "deadline": deadline_of(env, arguments),
        }
    )
    return task._mobile_detail()
