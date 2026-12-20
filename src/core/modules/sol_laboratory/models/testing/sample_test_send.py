from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestSendBase
else:
    SampleTestSendBase = object


# Chỉ Tiêu Của Mẫu: the tester sends the entered result for approval from the test itself.
class SampleTestSend(models.Model, SampleTestSendBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # The reported result the tester entered and has not sent for approval yet; empty when there is none.
        result_to_send_id = fields.Many2one(MODEL_TEST_RESULT, compute="_compute_result_to_send_id")
        # True when the current user may sign the result off to send it for approval.
        can_send_result = fields.Boolean(compute="_compute_result_to_send_id")
        # True when the test has a draft result that is not sent for approval yet.
        has_draft_result = fields.Boolean(compute="_compute_result_to_send_id")
        # True when the tester may book a machine for a draft result of the test.
        can_book_result_machine = fields.Boolean(compute="_compute_result_to_send_id")

    @api.depends_context("uid")
    @api.depends(
        "result_ids.status", "result_ids.is_reported", "result_ids.is_replaced", "result_ids.can_book_machine", "status"
    )
    def _compute_result_to_send_id(self):
        for test in self:
            result = test.result_ids.filtered(lambda result: result.is_reported and result.status == "none")[:1]
            test.result_to_send_id = result
            test.has_draft_result = bool(result)
            test.can_send_result = bool(result) and result.approval_can_sign
            test.can_book_result_machine = any(test.result_ids.mapped("can_book_machine"))

    def action_enter_result(self):
        """Open the draft result for editing when the test has one, else a new result."""
        self.ensure_one()
        self._sync_step_log()
        draft = self.result_to_send_id
        if not draft:
            return super().action_enter_result()
        return {
            "type": "ir.actions.act_window",
            "res_model": MODEL_TEST_RESULT,
            "res_id": draft.id,
            "views": [(False, "form")],
        }

    def action_book_result_machine(self):
        """Open the booking of a machine for the draft result."""
        self.ensure_one()
        result = self.result_ids.filtered(lambda result: result.can_book_machine)[:1]
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Book a Machine"),
            "res_model": "medilab.test.result.book.machine",
            "view_mode": "form",
            "target": "new",
            "context": {"default_result_id": result.id},
        }

    def action_send_result(self):
        """Open the signing of the entered result, as its Send for Approval does."""
        self.ensure_one()
        return self.result_to_send_id.with_context(review_signature=True).action_request_sign()
