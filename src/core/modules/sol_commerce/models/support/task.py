from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_SUPPORT_REQUEST
from odoo.addons.sol_commerce.constants.support import SUPPORT_ACTION, SUPPORT_TAKE_ACTION, SUPPORT_WAITING_TRIGGER
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskBase
else:
    TaskBase = object


# Nhiệm Vụ: claiming the task of a support request waiting in the Sales queue takes the request, which gives the
# salesperson its task to answer it.
class Task(models.Model, TaskBase):
    _inherit = MODEL_TASK

    def action_claim(self):
        waiting = self.filtered(lambda task: task.sudo()._waits_for_support_take())
        if not waiting:
            return super().action_claim()
        person = self.env[MODEL_PERSON]._current()
        for task in waiting.sudo():
            if task.assignee_id or task.status != "open":
                raise UserError(self.env._("%s is already claimed.", task.name))
            if not task._claimable_by(person):
                raise UserError(self.env._("%s waits in a queue you do not belong to.", task.name))
        requests = self.env[MODEL_SUPPORT_REQUEST].browse(waiting.sudo().mapped("document_id"))
        requests.action_take()
        others = self - waiting
        if others:
            super(Task, others).action_claim()
        answers = self.env[MODEL_TASK]._system_tasks_of(requests, SUPPORT_ACTION)
        return (others | answers.with_env(self.env))._claimed_action()

    def _waits_for_support_take(self):
        self.ensure_one()
        return (
            self.linked_by_system
            and self.document_model == MODEL_SUPPORT_REQUEST
            and self.action == SUPPORT_TAKE_ACTION
            and self.type_id.trigger == SUPPORT_WAITING_TRIGGER
        )
