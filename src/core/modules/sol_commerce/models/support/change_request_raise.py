from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from odoo.addons.sol_commerce.constants.models import MODEL_SUPPORT_REQUEST
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CHANGE_REQUEST_RAISE,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request_raise as ChangeRequestRaiseBase
else:
    ChangeRequestRaiseBase = object


# Tạo Yêu Cầu Thay Đổi: the salesperson of a support request asks for a correction of its order's issued report.
class ChangeRequestRaise(models.TransientModel, ChangeRequestRaiseBase):
    _inherit = MODEL_CHANGE_REQUEST_RAISE

    if not TYPE_CHECKING:
        # The support request the correction is asked from.
        support_request_id = fields.Many2one(MODEL_SUPPORT_REQUEST, string="Support Request")

    def action_raise(self):
        self.ensure_one()
        support = self.support_request_id
        if not support:
            return super().action_raise()
        # Sales neither read nor deliver reports: whoever handles the request raises the change request on its order's
        # report, which the report's change-request chain then approves or rejects.
        support.check_access("write")
        report = support._correctable_report()
        if self.document_model != MODEL_TEST_REPORT or self.document_id != report.id:
            raise UserError(self.env._("A support request asks for a correction of its order's report only."))
        request = (
            self.env[MODEL_CHANGE_REQUEST]
            .sudo()
            ._raise(MODEL_TEST_REPORT, report.id, self.requested_change, self.reason)
        )
        support.sudo().change_request_ids = [Command.link(persisted_id(request))]
        support.sudo().message_post(
            body=self.env._(
                "Change request %(code)s asks the laboratory to correct report %(report)s: %(change)s",
                code=request.code,
                report=report.display_name,
                change=self.requested_change,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return {"type": "ir.actions.act_window_close"}
