from typing import TYPE_CHECKING, Literal

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.approvals import STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_TEST_RESULT, MODEL_WORKFLOW_CONFIRMATION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_workflow_confirmation as WorkflowConfirmationBase
else:
    WorkflowConfirmationBase = object


# Xác Nhận Thao Tác
class WorkflowConfirmation(models.TransientModel, WorkflowConfirmationBase):
    _name = MODEL_WORKFLOW_CONFIRMATION
    _description = "Workflow Confirmation"

    if not TYPE_CHECKING:
        # The result being taken back to draft.
        result_id = fields.Many2one(MODEL_TEST_RESULT, readonly=True, ondelete="cascade")
        # The sample that will receive its missing laboratory folders.
        sample_id = fields.Many2one(MODEL_SAMPLE, readonly=True, ondelete="cascade")
        # The affected record and what confirming will change.
        summary = fields.Text(readonly=True, required=True)
        # Measurement warning carried by the pending result.
        warning = fields.Text(readonly=True)

    @api.model
    def _open(
        self,
        title: str,
        summary: str,
        *,
        result_id: int | Literal[False] = False,
        sample_id: int | Literal[False] = False,
        warning: str | Literal[False] = False,
    ):
        step = self.create(
            {
                "result_id": result_id,
                "sample_id": sample_id,
                "summary": summary,
                "warning": warning,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": self._name,
            "res_id": step.id,
            "views": [[False, "form"]],
            "target": "new",
        }

    def action_confirm(self):
        self.ensure_one()
        if self.sample_id and not self.result_id:
            return self.sample_id.with_context(review_laboratory_folders=False).action_create_laboratory_folders()
        if self.result_id and not self.sample_id and self.result_id.status == STATE_REQUESTED:
            self.result_id.with_context(review_retraction=False).action_withdraw()
            return {"type": "ir.actions.act_window_close"}
        raise UserError(self.env._("This action is no longer available."))
