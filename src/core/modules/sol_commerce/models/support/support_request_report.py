from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_SUPPORT_REQUEST
from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST, MODEL_TEST_REPORT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_support_request as SupportRequestBase
else:
    SupportRequestBase = object

# Statuses of a report on which a change can be requested.
CORRECTABLE_STATUSES = ("issued", "delivered")


# Yêu Cầu Hỗ Trợ: the current report of the request's order, and the corrections of it raised from the request.
class SupportRequestReport(models.Model, SupportRequestBase):
    _inherit = MODEL_SUPPORT_REQUEST

    if not TYPE_CHECKING:
        # Number of the current issued report of the request's order.
        report_code = fields.Char(related="order_id.report_code", string="Report")
        # The change requests raised from this request on its order's report.
        change_request_ids = fields.Many2many(
            MODEL_CHANGE_REQUEST,
            "medilab_support_request_change_request_rel",
            "support_request_id",
            "change_request_id",
            string="Change Requests",
            readonly=True,
            copy=False,
        )
        # Each change request raised from this request, with its status, for Sales, who do not read change requests.
        correction_summary = fields.Char(string="Corrections", compute="_compute_correction_summary", compute_sudo=True)

    @api.depends("change_request_ids.status")
    def _compute_correction_summary(self):
        for request in self:
            labels = dict(request.change_request_ids._fields["status"]._description_selection(self.env))
            request.correction_summary = (
                ", ".join(f"{change.code} {labels[change.status or '']}" for change in request.change_request_ids)
                or False
            )

    def _correctable_report(self):
        """The issued or sent report of the request's order, on which a correction can be requested."""
        self.ensure_one()
        report = self.order_id.sudo()._current_report()
        if not report or report.status not in CORRECTABLE_STATUSES:
            raise UserError(self.env._("The order of this request has no issued report to correct."))
        return report

    def action_request_correction(self):
        """Ask the laboratory to correct the order's issued report the customer says is wrong."""
        self.ensure_one()
        self.check_access("write")
        if self.status == "closed":
            raise UserError(self.env._("%s is closed.", self.display_name))
        report = self._correctable_report()
        action = self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_change_request_raise")
        action["context"] = {
            "default_document_model": MODEL_TEST_REPORT,
            "default_document_id": report.id,
            "default_reason": self.env._(
                "Support request %(request)s: %(subject)s", request=self.code, subject=self.subject
            ),
            "default_support_request_id": self.id,
        }
        return action
