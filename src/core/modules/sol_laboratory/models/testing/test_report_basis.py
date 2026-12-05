from datetime import UTC
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_REGULATION, MODEL_SAMPLE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import OPEN_STATUSES, UNREPORTED_SAMPLE_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportBasisBase
else:
    TestReportBasisBase = object


# Phiếu Kết Quả: the Lab Head confirms the comparison basis of a regulation that expired during testing before signing.
class TestReportBasis(models.Model, TestReportBasisBase):
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        # The regulations the reported samples are compared with that are no longer in force.
        expired_regulation_ids = fields.Many2many(
            MODEL_REGULATION, string="Expired Regulations", compute="_compute_basis", compute_sudo=True
        )
        # True while an expired regulation waits for the Lab Head to confirm it as the comparison basis.
        basis_unconfirmed = fields.Boolean(compute="_compute_basis", compute_sudo=True)
        # Which expired regulations wait for that confirmation; empty when none does.
        basis_notice = fields.Char(compute="_compute_basis", compute_sudo=True)
        # Person who confirmed the comparison basis of the expired regulations.
        basis_confirmed_by_id = fields.Many2one(
            MODEL_PERSON, string="Basis Confirmed By", readonly=True, copy=False, ondelete="restrict"
        )
        # When the comparison basis was confirmed.
        basis_confirmed_at = fields.Datetime(string="Basis Confirmed At", readonly=True, copy=False)

    @api.depends(
        "request_id.sample_ids.regulation_id.valid_until",
        "request_id.sample_ids.status",
        "status",
        "basis_confirmed_at",
    )
    def _compute_basis(self):
        today = self.env[MODEL_SAMPLE]._company_today()
        zone = ZoneInfo(self.env.company.tz or "UTC")
        for report in self:
            samples = report.request_id.sample_ids.filtered(
                lambda sample: sample.status not in UNREPORTED_SAMPLE_STATUSES
            )
            expired = samples.regulation_id.filtered(lambda regulation: regulation._expired(today))
            report.expired_regulation_ids = expired
            # A confirmation covers the regulations that had expired by then, not one that expired after it.
            confirmed_on = report.basis_confirmed_at and (
                report.basis_confirmed_at.replace(tzinfo=UTC).astimezone(zone).date()
            )
            report.basis_unconfirmed = report.status in OPEN_STATUSES and any(
                not confirmed_on or (regulation.valid_until and regulation.valid_until >= confirmed_on)
                for regulation in expired
            )
            report.basis_notice = report.basis_unconfirmed and report._basis_refusal()

    def action_confirm_basis(self):
        """The Lab Head confirms that the results stay compared with the regulations the samples keep, though they are
        no longer in force."""
        self.ensure_one()
        self._check_permission("sign")
        person = self.env[MODEL_PERSON]._current()
        if not person:
            raise UserError(self.env._("Only a person can confirm a comparison basis."))
        if not self.basis_unconfirmed:
            raise UserError(self.env._("%s has no expired regulation waiting for confirmation.", self.display_name))
        self.sudo().write({"basis_confirmed_by_id": person.id, "basis_confirmed_at": fields.Datetime.now()})
        return True

    def _approval_check_actor(self, rejecting=False):
        level = super()._approval_check_actor(rejecting)
        if not rejecting:
            for report in self.filtered("basis_unconfirmed"):
                raise UserError(report._basis_refusal())
        return level

    def _basis_refusal(self):
        self.ensure_one()
        codes = [code for code in self.sudo().expired_regulation_ids.mapped("code") if code]
        return self.env._(
            "%(regulations)s is no longer in force; the lab head confirms it as the comparison basis before signing.",
            regulations=", ".join(codes),
        )
