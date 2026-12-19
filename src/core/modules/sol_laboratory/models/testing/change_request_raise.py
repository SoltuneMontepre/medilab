from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CHANGE_REQUEST_RAISE,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request_raise as ChangeRequestRaiseBase
else:
    ChangeRequestRaiseBase = object


# Tạo Yêu Cầu Thay Đổi
class ChangeRequestRaise(models.TransientModel, ChangeRequestRaiseBase):
    _name = MODEL_CHANGE_REQUEST_RAISE
    _description = "Raise a Change Request"

    if not TYPE_CHECKING:
        # Technical name of the document to change.
        document_model = fields.Char(required=True)
        # Id of the version of the document to change.
        document_id = fields.Many2oneReference(model_field="document_model", required=True)
        # The document to change, shown so the person sees what the request is about.
        document_name = fields.Char(compute="_compute_document_name")
        # For a report: the results printed on it, which the person may choose to correct.
        available_result_ids = fields.Many2many(
            MODEL_TEST_RESULT, compute="_compute_available_result_ids", compute_sudo=True
        )
        # For a report: the results to correct; each is corrected through its own change request, which joins the
        # report's. None chosen asks for a change of the report itself.
        result_ids = fields.Many2many(
            MODEL_TEST_RESULT,
            string="Results to Correct",
            domain="[('id', 'in', available_result_ids)]",
        )
        # What to change.
        requested_change = fields.Text(string="What to Change", required=True)
        # Why the change is needed.
        reason = fields.Text(required=True)

    @api.depends("document_model", "document_id")
    def _compute_document_name(self):
        for wizard in self:
            document = wizard.document_model in self.env and self.env[wizard.document_model].browse(wizard.document_id)
            wizard.document_name = document.sudo().display_name if document else False

    @api.depends("document_model", "document_id")
    def _compute_available_result_ids(self):
        for wizard in self:
            wizard.available_result_ids = (
                self.env[MODEL_TEST_REPORT].browse(wizard.document_id).result_ids
                if wizard.document_model == MODEL_TEST_REPORT
                else self.env[MODEL_TEST_RESULT]
            )

    def action_raise(self):
        self.ensure_one()
        if self.document_model == MODEL_TEST_REPORT and self.result_ids:
            requests = self.env[MODEL_CHANGE_REQUEST]
            for result in self.result_ids:
                requests |= self.env[MODEL_CHANGE_REQUEST]._raise(
                    MODEL_TEST_RESULT, result.id, self.requested_change, self.reason
                )
            return requests[0]._get_records_action()
        request = self.env[MODEL_CHANGE_REQUEST]._raise(
            self.document_model, self.document_id, self.requested_change, self.reason
        )
        return request._get_records_action()
