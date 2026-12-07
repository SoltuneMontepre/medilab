from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_PERSON, MODEL_TASK
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_QUEUED
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_ROLE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskQueueNoticeBase
else:
    TaskQueueNoticeBase = object


# Nhiệm Vụ: the people who can claim a task are told when it starts waiting in their queue, except the person whose
# action put it there. Testing tasks are left out: the department's own scan queues them and its plan books them.
class TaskQueueNotice(models.Model, TaskQueueNoticeBase):
    _inherit = MODEL_TASK

    @api.model_create_multi
    def create(self, vals_list):
        tasks = super().create(vals_list)
        tasks._notify_queue()
        return tasks

    def write(self, vals):
        moved = (
            self.filtered(lambda task: vals["department_id"] != task.department_id.id)
            if "department_id" in vals
            else self.browse()
        )
        result = super().write(vals)
        moved._notify_queue()
        return result

    def _notify_queue(self):
        if self.env.context.get("install_mode"):
            return
        actor = self.env[MODEL_PERSON]._current()
        waiting = (self - self.filtered_domain(self._testing_domain())).sudo()
        for task in waiting.filtered(lambda item: item.status == "open" and not item.assignee_id):
            partners = (task._queue_people() - actor).user_id.partner_id
            if not partners:
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_TASK_QUEUED,
                task,
                f"task:{task.id}:queued:{task.department_id.id or task.type_id.route}",
                lambda env, task=task: env._(
                    "%s waits in your queue. Claim it to work on it.", task.with_env(env).name
                ),
                subject=lambda env, task=task: task.with_env(env).name,
                partners=partners,
            )

    def _queue_people(self):
        """The active people with a login who can claim the task from the queue it waits in."""
        self.ensure_one()
        people = self.env[MODEL_PERSON].sudo()
        if self.department_id:
            people = people.search([("department_id", "=", self.department_id.id)])
        elif self.type_id.route == "role":
            people = self.type_id.role_id.person_ids
        elif self.type_id.route == "administrator":
            people = self.env.ref(ADMINISTRATOR_ROLE).sudo().person_ids
        return people.filtered(lambda person: person.active and bool(person.user_id))
