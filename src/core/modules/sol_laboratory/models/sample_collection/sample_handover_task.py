from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_SAMPLE_HANDOVER, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import RECEIVE_ACTION, SAMPLE_HANDED_OVER_TRIGGER

if TYPE_CHECKING:
    from medilab_model_types import (
        Model_medilab_sample_handover as SampleHandoverTaskBase,
        Model_medilab_task as TaskBase,
    )
else:
    SampleHandoverTaskBase = object
    TaskBase = object


# Bàn Giao Tới Phòng Ban: a handover waits in its department's queue as a receipt task until a person of the department
# receives the sample, from the task, the list of handovers or by scanning its label.
class SampleHandoverTask(models.Model, SampleHandoverTaskBase):
    _name = MODEL_SAMPLE_HANDOVER
    _inherit = MODEL_SAMPLE_HANDOVER

    if not TYPE_CHECKING:
        # True when the current user may record that their department received the sample.
        can_receive = fields.Boolean(compute="_compute_can_receive")

    @api.depends("status", "department_id")
    @api.depends_context("uid")
    def _compute_can_receive(self):
        person = self.env[MODEL_PERSON]._current()
        delivering = self.filtered(
            lambda handover: (
                handover.status == "delivering"
                and bool(person)
                and handover.sudo().department_id == person.department_id
            )
        )
        editable = delivering.filtered("id")._filtered_access("write")
        for handover in self:
            handover.can_receive = handover in editable

    @api.model_create_multi
    def create(self, vals_list):
        handovers = super().create(vals_list)
        tasks = self.env[MODEL_TASK]
        for handover in handovers.sudo().filtered(lambda handover: not handover.received_at):
            tasks._create_for_event(SAMPLE_HANDED_OVER_TRIGGER, document=handover, department=handover.department_id)
        handovers.sudo().sample_id.request_id._close_department_handover()
        return handovers

    def write(self, vals):
        result = super().write(vals)
        if vals.get("received_at"):
            self.env[MODEL_TASK]._close_for_document(self, RECEIVE_ACTION)
        return result

    def unlink(self):
        self.env[MODEL_TASK]._cancel_for_document(self, RECEIVE_ACTION)
        return super().unlink()

    def _cancel_unneeded_receipts(self):
        """Cancel the receipt tasks of the handovers still delivering whose department no longer needs the sample: it
        is cancelled, or none of its tests the department does is still open."""
        unneeded = self.sudo().filtered(lambda handover: not handover.received_at and not handover._sample_needed())
        if unneeded:
            self.env[MODEL_TASK]._cancel_for_document(unneeded, RECEIVE_ACTION)

    def _sample_needed(self):
        self.ensure_one()
        sample = self.sample_id
        return sample.status != "cancelled" and any(
            department == self.department_id and test.status != "cancelled"
            for test, department in sample._department_by_test().items()
        )

    @api.model
    def _cancel_stuck_receipt_tasks(self):
        """Cancel the open receipt tasks of the handovers whose department no longer needs the sample."""
        tasks = self.env[MODEL_TASK].sudo().search(
            self.env[MODEL_TASK]._system_tasks_domain(MODEL_SAMPLE_HANDOVER, RECEIVE_ACTION)
        )
        self.sudo().browse(set(tasks.mapped("document_id"))).exists()._cancel_unneeded_receipts()

    def _mobile_opened(self):
        """Medilab Mobile opens a handover, such as its receipt task's document, on its sample, where the department
        records the receipt; the hop to the sample runs with full rights, and the app reads the sample with the person's
        own."""
        self.ensure_one()
        return self.sudo().sample_id.with_env(self.env)

    def action_receive(self):
        for handover in self:
            handover._record_department_receipt()


# Nhiệm Vụ: lets a department user confirm receipt of a handed-over sample straight from the task list.
class TaskSampleHandoverReceipt(models.Model, TaskBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # True when the task is an active department receipt task whose handover the user may receive now.
        can_confirm_handover_receipt = fields.Boolean(compute="_compute_can_confirm_handover_receipt")

    @api.depends("document_model", "document_id", "status", "assignee_id")
    @api.depends_context("uid")
    def _compute_can_confirm_handover_receipt(self):
        handover_env = self.env[MODEL_SAMPLE_HANDOVER]
        for task in self:
            if (
                task.document_model == MODEL_SAMPLE_HANDOVER
                and task.document_id
                and task.status in ("assigned", "in_progress")
            ):
                handover = handover_env.browse(task.document_id).exists()
                task.can_confirm_handover_receipt = bool(handover and handover.can_receive)
            else:
                task.can_confirm_handover_receipt = False

    def action_confirm_handover_receipt(self):
        """Confirm physical receipt of the sample from the task row, closing the receipt task."""
        handover_env = self.env[MODEL_SAMPLE_HANDOVER]
        for task in self:
            if not task.can_confirm_handover_receipt:
                raise UserError(self.env._("%s is not waiting for department receipt.", task.display_name))
            handover = handover_env.browse(task.document_id).exists()
            handover.action_receive()
