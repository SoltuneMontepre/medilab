"""What happens next after a change, and for whom, read back from what the system created: the open tasks it linked to
a document, and the level of its signing chain a document waits for. Each step is {"label", "who", "record"}, with
the chip of the task, or else of its document, when the person may read one. Nothing here is inferred or changed."""

from odoo.addons.sol_assistant.services.records import chips
from odoo.addons.sol_laboratory.constants.models import MODEL_APPROVAL_MIXIN, MODEL_TASK

# The model methods and fields these readers rely on.
USES = [
    (MODEL_TASK, "_system_tasks_of"),
    (MODEL_TASK, "name"),
    (MODEL_TASK, "assignee_id"),
    (MODEL_TASK, "department_id"),
    (MODEL_TASK, "type_id"),
    (MODEL_APPROVAL_MIXIN, "_approval_next_level"),
    (MODEL_APPROVAL_MIXIN, "_approval_open_rows"),
    (MODEL_APPROVAL_MIXIN, "_approval_department"),
]


def chip(env, *records):
    """The chip of the first of the records the person may read; None when they may read none."""
    for record in records:
        found = chips(env, [record.with_env(env)]) if record else []
        if found:
            return found[0]
    return None


def task_holder(env, task):
    """Who has the task, in the person's language: its assignee, or else the queue it waits in."""
    task = task.sudo().with_context(lang=env.lang)
    if task.assignee_id:
        return task.assignee_id.name
    if task.department_id:
        return task.department_id.name
    if task.type_id.route == "role" and task.type_id.role_id:
        return task.type_id.role_id.name
    if task.type_id.route == "administrator":
        return env._("Administrator")
    return ""


def task_steps(env, documents):
    """The open tasks the system linked to the documents, each with who has it now."""
    steps = []
    for document in documents:
        for task in env[MODEL_TASK]._system_tasks_of(document, None).with_context(lang=env.lang):
            steps.append({"label": task.name, "who": task_holder(env, task), "record": chip(env, task, document)})
    return steps


def signer_steps(env, waiting):
    """The level of its signing chain each document waits for. waiting holds (document, label) pairs; a document whose
    chain is fully signed waits for nobody."""
    steps = []
    for document, label in waiting:
        signed = document.sudo().with_context(lang=env.lang)
        level = signed._approval_next_level(signed._approval_open_rows())
        if not level:
            continue
        who = level.role_id.name or ""
        department = signed._approval_department() if level.same_department else None
        if department:
            who = env._("%(role)s of %(department)s", role=who, department=department.name)
        steps.append({"label": label, "who": who, "record": chip(env, document)})
    return steps


def with_next(env, text, records, steps):
    """A confirmation with the chips of its records and what happens next."""
    return {"text": text, "records": chips(env, records), "next": steps}
