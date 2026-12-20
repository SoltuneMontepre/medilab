from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.sol_laboratory.constants.catalog import KIND_ACCREDITATION
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_RISK_ASSESSMENT,
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_TEST_REPORT,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_accreditation_risk_assessment as AccreditationRiskAssessmentBase
else:
    AccreditationRiskAssessmentBase = object

STATUSES = [("draft", "Draft"), ("approved", "Approved")]


# Đánh Giá Rủi Ro Gián Đoạn Công Nhận
class AccreditationRiskAssessment(models.Model, AccreditationRiskAssessmentBase):
    _name = MODEL_ACCREDITATION_RISK_ASSESSMENT
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Accreditation Risk Assessment"
    _order = "id desc"
    _rec_name = "lapsed_certificate_id"
    # Approving the assessment is signing it.
    _permission_actions = ("create", "edit", "sign", "delete")

    if not TYPE_CHECKING:
        # The certificate whose renewal was pending while the results were entered.
        lapsed_certificate_id = fields.Many2one(
            MODEL_ACCREDITATION_CERTIFICATE,
            string="Lapsed Certificate",
            required=True,
            ondelete="restrict",
            index=True,
            domain="[('renewal_pending', '=', True), ('kind', '=', 'accreditation')]",
        )
        # The accreditation that renews it; it must be active and valid on the day of approval.
        renewed_certificate_id = fields.Many2one(
            MODEL_ACCREDITATION_CERTIFICATE,
            string="Renewed Certificate",
            ondelete="restrict",
            domain="[('kind', '=', 'accreditation')]",
        )
        # How the lapse affects the results entered during it, and what was done about it.
        assessment = fields.Text(required=True)
        # Draft until quality assurance approves it; an approved assessment cannot change.
        status = fields.Selection(STATUSES, default="draft", required=True, readonly=True, copy=False)
        # The person who approved the assessment.
        approved_by_id = fields.Many2one(
            MODEL_PERSON, string="Approved By", readonly=True, copy=False, ondelete="restrict"
        )
        # When the assessment was approved.
        approved_at = fields.Datetime(string="Approved At", readonly=True, copy=False)
        # The reports the lapse holds from the customer, issued or not.
        held_report_ids = fields.Many2many(
            MODEL_TEST_REPORT, string="Held Reports", compute="_compute_held_report_ids", compute_sudo=True
        )
        # Number of reports the lapse holds.
        held_report_count = fields.Integer(
            string="Held Reports Count", compute="_compute_held_report_ids", compute_sudo=True
        )
        # True when the current user may approve the assessment now.
        can_approve = fields.Boolean(compute="_compute_can_approve")

    @api.depends("lapsed_certificate_id", "status")
    def _compute_held_report_ids(self):
        for assessment in self:
            lapsed = assessment.lapsed_certificate_id
            reports = lapsed._held_reports() if lapsed and assessment.status == "draft" else None
            assessment.held_report_ids = reports or self.env[MODEL_TEST_REPORT]
            assessment.held_report_count = len(assessment.held_report_ids)

    @api.depends_context("uid")
    @api.depends("status")
    def _compute_can_approve(self):
        may_approve = self._has_permission("sign")
        for assessment in self:
            assessment.can_approve = may_approve and assessment.status == "draft"

    @api.constrains("lapsed_certificate_id", "renewed_certificate_id")
    def _check_certificates(self):
        for assessment in self:
            if assessment.lapsed_certificate_id == assessment.renewed_certificate_id:
                raise ValidationError(self.env._("A certificate cannot renew itself."))

    def write(self, vals):
        if not self.env.su and any(assessment.status == "approved" for assessment in self):
            raise UserError(self.env._("An approved risk assessment cannot be changed."))
        return super().write(vals)

    def unlink(self):
        if any(assessment.status == "approved" for assessment in self):
            raise UserError(self.env._("An approved risk assessment cannot be deleted."))
        return super().unlink()

    def action_approve(self):
        """Approve the assessment: the reports the lapse held are released to their customers, and the lapsed
        certificate's renewal is no longer pending."""
        if not self._has_permission("sign"):
            raise UserError(self.env._("Your role may not approve accreditation risk assessments."))
        today = self.env[MODEL_ACCREDITATION_CERTIFICATE]._laboratory_today()
        for assessment in self.sudo():
            refusal = assessment._approval_refusal(today)
            if refusal:
                raise UserError(refusal)
            reports = assessment.lapsed_certificate_id._held_reports()
            assessment.write(
                {
                    "status": "approved",
                    "approved_by_id": self.env[MODEL_PERSON]._current().id,
                    "approved_at": fields.Datetime.now(),
                }
            )
            assessment.lapsed_certificate_id.renewal_pending = False
            reports.invalidate_recordset(["withheld_for_accreditation"])
            released = reports.filtered(
                lambda report: report.status == "issued" and not report.withheld_for_accreditation
            )
            for report in released:
                report._notify_issued()
        return True

    def _approval_refusal(self, today):
        """Why the assessment cannot be approved on that day; empty when it can."""
        self.ensure_one()
        if self.status != "draft":
            return self.env._("Risk assessment of %s is already approved.", self.lapsed_certificate_id.code)
        lapsed = self.lapsed_certificate_id
        if not lapsed.renewal_pending:
            return self.env._("The renewal of %s is not pending, so there is no lapse to close.", lapsed.code)
        renewed = self.renewed_certificate_id
        if not renewed:
            return self.env._("Choose the certificate that renews %s before approving.", lapsed.code)
        if renewed.kind != KIND_ACCREDITATION:
            return self.env._(
                "%(renewed)s is not an accreditation, so it cannot renew the accreditation %(lapsed)s.",
                renewed=renewed.code,
                lapsed=lapsed.code,
            )
        valid = renewed.active and (not renewed.valid_from or renewed.valid_from <= today)
        valid = valid and (not renewed.valid_until or renewed.valid_until >= today)
        if not valid:
            return self.env._(
                "%(renewed)s is not valid today, so the lapse of %(lapsed)s cannot be closed yet.",
                renewed=renewed.code,
                lapsed=lapsed.code,
            )
        return ""

    def action_open_held_reports(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Held Reports"),
            "res_model": MODEL_TEST_REPORT,
            "view_mode": "list,form",
            "domain": [("id", "in", self.held_report_ids.ids)],
        }
