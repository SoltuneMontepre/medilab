"""Assigning every unfinished testing task of a sample in a department to one person, as the task's Assign Sample
button does: it opens the assign dialog on those tasks, whose checks apply."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.task_assignment import assignee_of
from odoo.addons.sol_assistant.operations.task_changes import me, task_of
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.summaries import change, fields_summary
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK, MODEL_TASK_REASSIGN

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    *(
        (MODEL_TASK, name)
        for name in (
            "action_assign_sample",
            "_may_assign",
            "_mobile_detail",
            "document_model",
            "status",
            "can_edit",
            "assignee_id",
        )
    ),
    *(
        (MODEL_TASK_REASSIGN, name)
        for name in (
            "action_confirm",
            "task_ids",
            "department_id",
            "assignee_id",
            "reason",
            "authorization_required",
            "authorized_person_ids",
            "reason_required",
        )
    ),
]

DIALOG_FIELDS = ["task_ids", "department_id", "assignee_id"]


def sample_tasks(env, arguments):
    """The tasks Assign Sample opens the dialog on, the dialog with the person and reason filled in, and the assignee.
    A person the dialog would not offer, and a move without a reason, are refused as the dialog refuses them."""
    task = task_of(env, arguments)
    if task.document_model != MODEL_SAMPLE_TEST or task.status in ("done", "cancelled"):
        raise OperationRefused(env._("%s is not an unfinished testing task of a sample.", task.name))
    if not task.can_edit or not task._may_assign():
        raise OperationRefused(env._("You may not assign %s.", task.name))
    tasks = env[MODEL_TASK].browse(task.action_assign_sample()["context"]["active_ids"])
    assignee = assignee_of(env, arguments)
    if not assignee:
        raise OperationRefused(env._("Say who takes the sample's tests."))
    dialogs = env[MODEL_TASK_REASSIGN].with_context(active_ids=tasks.ids)
    values = dialogs.default_get(DIALOG_FIELDS) | {
        "assignee_id": assignee.id,
        "reason": (arguments.get("reason") or "").strip() or False,
    }
    dialog = dialogs.new(values)
    if dialog.authorization_required and assignee not in dialog.authorized_person_ids._origin:
        offered = dialog.authorized_person_ids._origin.filtered(
            lambda person: person.department_id == dialog.department_id
        )
        raise OperationRefused(
            env._(
                "%(person)s is not authorized for every test of the sample; who is: %(people)s.",
                person=assignee.name,
                people=", ".join(offered.mapped("name")) or env._("nobody in the department"),
            )
        )
    if dialog.department_id and assignee.department_id != dialog.department_id:
        raise OperationRefused(
            env._("%(person)s is not in %(department)s.", person=assignee.name, department=dialog.department_id.name)
        )
    if dialog.reason_required and not values["reason"]:
        raise OperationRefused(env._("Some of these tasks move from another person; ask the person why."))
    return tasks, assignee, values


def assign_sample_tier(env, arguments):
    """Taking a sample's unassigned tasks for oneself is the person's own work; giving them to anyone else asks
    first."""
    tasks, assignee, _values = sample_tasks(env, arguments)
    return TIER_WRITE if assignee == me(env) and not tasks.assignee_id else TIER_CONFIRM


def assign_sample_summary(env, arguments):
    tasks, assignee, values = sample_tasks(env, arguments)
    return fields_summary(
        tasks[:1],
        [
            change(env._("Tasks"), "", ", ".join(tasks[:LIST_LIMIT].mapped("name"))),
            change(env._("Assignee"), ", ".join(tasks.assignee_id.mapped("name")), assignee.name),
            values["reason"] and change(env._("Reason"), "", values["reason"]),
        ],
    )


@assistant_operation(
    "task.assign_sample",
    "Assign every unfinished testing task of a sample in the task's department to one person, as the task's Assign "
    "Sample button does. Give any testing task of the sample, the person from record.find of an assignee, and the "
    "reason when a task moves from someone else. The person must be in the department and authorized for every "
    "test's parameter.",
    {
        "type": "object",
        "properties": {
            "task_id": {"type": "integer", "description": "Any testing task of the sample, from task.list"},
            "assignee_id": {"type": "integer", "description": "The person's id, from record.find of an assignee"},
            "reason": {"type": "string", "description": "Why tasks move from another person, as the person wrote it"},
        },
        "required": ["task_id", "assignee_id"],
        "additionalProperties": False,
    },
    assign_sample_tier,
    category="tasks",
    summary=assign_sample_summary,
    label=_lt("Assigning a sample's tests"),
    done_label=_lt("Assigned a sample's tests"),
    records=lambda env, arguments, data: [env[MODEL_TASK].browse(data["ids"])],
    confirmation=lambda env, arguments, data: env._(
        "%(count)s tasks went to %(person)s.",
        count=len(data["ids"]),
        person=env[MODEL_TASK].browse(data["ids"][:1]).assignee_id.name or "",
    ),
)
def assign_sample(env, arguments):
    tasks, _assignee, values = sample_tasks(env, arguments)
    env[MODEL_TASK_REASSIGN].with_context(active_ids=tasks.ids).create(values).action_confirm()
    return {"ids": tasks.ids, "tasks": [task._mobile_detail() for task in tasks[:LIST_LIMIT]]}
