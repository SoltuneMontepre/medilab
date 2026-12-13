"""The assistant's change of a task's name, note and deadline, through the write of the task's side drawer, which
keeps the task form's rule on who may edit a task and leaves the document a task opens as the system linked it."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.sample_tests import local_utc
from odoo.addons.sol_assistant.operations.task_changes import changed_task, task_of, the_task
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.summaries import change, fields_summary
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.models.tasks.task import FINAL_STATUSES

NOTE_ADD = "add"
NOTE_REPLACE = "replace"

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_TASK, name)
        for name in ("update_drawer_task", "can_edit", "is_mine", "name", "note", "deadline", "_mobile_detail")
    ),
]

UPDATE_ARGUMENTS = {
    "type": "object",
    "properties": {
        "task_id": {"type": "integer", "description": "The task's id"},
        "name": {"type": "string", "description": "The task's new name"},
        "note": {"type": "string", "description": "The text to add to the task's note, or to replace it with"},
        "note_mode": {
            "type": "string",
            "enum": [NOTE_ADD, NOTE_REPLACE],
            "description": "add, the default, puts the text under the note the task has; replace puts it in its place",
        },
        "deadline": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
    },
    "required": ["task_id"],
    "additionalProperties": False,
}


def editable_task(env, arguments):
    """The task named, which the person may edit as on its form: not one they only read, nor a finished one."""
    task = task_of(env, arguments)
    if not task.can_edit or task.status in FINAL_STATUSES:
        raise OperationRefused(env._("You cannot edit task %s.", task.name))
    return task


def new_values(env, arguments):
    """The task and the values the change writes on it: the name, the whole note and the deadline in UTC."""
    task = editable_task(env, arguments)
    values = {}
    if "name" in arguments:
        if not arguments["name"].strip():
            raise OperationRefused(env._("A task's name cannot be empty."))
        values["name"] = arguments["name"].strip()
    if "note" in arguments:
        added = arguments["note"].strip()
        keeps = arguments.get("note_mode", NOTE_ADD) == NOTE_ADD and task.note
        values["note"] = f"{task.note}\n{added}" if keeps else added
    if "deadline" in arguments:
        values["deadline"] = local_utc(env, arguments["deadline"], env._("The deadline"))
    if not values:
        raise OperationRefused(env._("Say what to change: the task's name, its note or its deadline."))
    return task, values


def note_change(env, arguments, task):
    """The note as the card shows it: the text added under the note the task has, or the note before and after."""
    if arguments.get("note_mode", NOTE_ADD) == NOTE_ADD and task.note:
        return change(env._("Note, added"), "", arguments["note"].strip())
    return change(env._("Note, replaced") if task.note else env._("Note"), task.note, arguments["note"].strip())


def update_summary(env, arguments):
    task, values = new_values(env, arguments)
    return fields_summary(
        task,
        [
            "name" in values and change(env._("Name"), task.name, values["name"]),
            "note" in values and note_change(env, arguments, task),
            "deadline" in values
            and change(
                env._("Deadline"),
                task.deadline and spoken_time(env, task.deadline),
                spoken_time(env, values["deadline"]),
            ),
        ],
    )


def updated(env, arguments, data):
    """What the task holds now of what was changed."""
    task = changed_task(env, data)
    changed = [name for name in ("name", "note", "deadline") if name in arguments]
    if changed == ["note"]:
        if arguments.get("note_mode", NOTE_ADD) == NOTE_REPLACE:
            return env._("The note of task %s was replaced.", task.name)
        return env._("The note was added to task %s.", task.name)
    if changed == ["deadline"] and task.deadline:
        return env._("Task %(task)s is now due %(when)s.", task=task.name, when=spoken_time(env, task.deadline))
    if changed == ["name"]:
        return env._("The task is now named %s.", task.name)
    if "deadline" in changed and task.deadline:
        return env._(
            "Task %(task)s was updated; it is due %(when)s.", task=task.name, when=spoken_time(env, task.deadline)
        )
    return env._("Task %s was updated.", task.name)


@assistant_operation(
    "task.update",
    "Change a task's name, its note or its deadline. A note is added under the note the task has unless the person "
    "asks to replace it. Only for a task the person may edit that is not finished or cancelled; the document a task "
    "opens, its type and whom it is assigned to do not change here.",
    UPDATE_ARGUMENTS,
    lambda env, arguments: TIER_WRITE if task_of(env, arguments).is_mine else TIER_CONFIRM,
    category="tasks",
    summary=update_summary,
    label=_lt("Updating a task"),
    done_label=_lt("Updated a task"),
    records=the_task,
    confirmation=updated,
)
def update_task(env, arguments):
    task, values = new_values(env, arguments)
    env[MODEL_TASK].update_drawer_task(task.id, values)
    return task._mobile_detail()
