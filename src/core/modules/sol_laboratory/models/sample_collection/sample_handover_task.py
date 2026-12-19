from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_SAMPLE_HANDOVER, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import RECEIVE_ACTION, SAMPLE_HANDED_OVER_TRIGGER

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_handover as SampleHandoverTaskBase
else:
    SampleHandoverTaskBase = object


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

    def _mobile_opened(self):
        """Medilab Mobile opens a handover, such as its receipt task's document, on its sample, where the department
        records the receipt; the hop to the sample runs with full rights, and the app reads the sample with the person's
        own."""
        self.ensure_one()
        return self.sudo().sample_id.with_env(self.env)

    def action_receive(self):
        for handover in self:
            handover._record_department_receipt()
