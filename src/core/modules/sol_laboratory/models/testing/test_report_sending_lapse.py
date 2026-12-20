from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportSendingLapseBase
else:
    TestReportSendingLapseBase = object


# Phiếu Kết Quả: a report with a result entered while its certificate's renewal was pending is held from the customer
# until quality assurance approves a risk assessment of the lapse.
class TestReportSendingLapse(models.Model, TestReportSendingLapseBase):
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        # True while a result of the report was entered during a certificate's lapse that no risk assessment approved
        # since closes: the report is not delivered, not offered in the portal and the customer is not told of it.
        withheld_for_accreditation = fields.Boolean(
            string="Held for Accreditation",
            compute="_compute_withheld_for_accreditation",
            search="_search_withheld_for_accreditation",
        )
        # The certificates whose lapse holds the report.
        withheld_certificate_names = fields.Char(compute="_compute_withheld_for_accreditation")
        delivery_stage = fields.Selection(selection_add=[("held_accreditation", "Held for Accreditation"), ("pickup",)])

    def _compute_withheld_for_accreditation(self):
        for report in self:
            certificates = report.sudo()._holding_certificates()
            report.withheld_for_accreditation = bool(certificates)
            report.withheld_certificate_names = ", ".join(str(code) for code in certificates.mapped("code")) or False

    def _holding_certificates(self):
        """The lapsed certificates of the report's results that no risk assessment approved after the result closes."""
        self.ensure_one()
        results = self.sudo().result_ids.filtered("lapsed_certificate_id")
        closed = {certificate: certificate._lapse_closed_at() for certificate in results.lapsed_certificate_id}

        def holds(result):
            closed_at = closed[result.lapsed_certificate_id]
            if not isinstance(closed_at, datetime):
                return True
            return isinstance(result.create_date, datetime) and result.create_date > closed_at

        return results.filtered(holds).lapsed_certificate_id

    def _search_withheld_for_accreditation(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise UserError(self.env._("Held for Accreditation is searched with True or False only."))
        results = self.env[MODEL_TEST_RESULT].sudo().search([("lapsed_certificate_id", "!=", False)])
        requests = results.sample_test_id.sample_id.request_id
        held = self.sudo().search([("request_id", "in", requests.ids)]).filtered("withheld_for_accreditation")
        positive = (operator == "=") == value
        return Domain("id", "in" if positive else "not in", held.ids)

    def _compute_delivery_stage(self):
        super()._compute_delivery_stage()
        for report in self.filtered(lambda item: item.delivery_stage == "waiting" and item.withheld_for_accreditation):
            report.delivery_stage = "held_accreditation"

    def _compute_can_record_delivery(self):
        super()._compute_can_record_delivery()
        for report in self.filtered("withheld_for_accreditation"):
            report.can_record_delivery = False

    def _held_for_accreditation_message(self):
        self.ensure_one()
        report = self.sudo()
        return self.env._(
            "%(report)s is held: a result was entered while the renewal of %(certificates)s was pending. It is "
            "released once quality assurance approves the risk assessment of the lapse.",
            report=report.display_name,
            certificates=report.withheld_certificate_names,
        )

    def _start_delivery_refusal(self):
        refusal = super()._start_delivery_refusal()
        if refusal or not self.sudo().withheld_for_accreditation:
            return refusal
        return self._held_for_accreditation_message()

    def _check_deliverable(self):
        for report in self.sudo().filtered("withheld_for_accreditation"):
            raise UserError(report.with_env(self.env)._held_for_accreditation_message())
        return super()._check_deliverable()

    def _notify_issued(self):
        """The customer is told of a held report once the risk assessment releases it."""
        if not self.sudo().withheld_for_accreditation:
            super()._notify_issued()

    @api.model
    def _portal_domain(self, user):
        domain = super()._portal_domain(user)
        held = self.sudo().search(domain).filtered("withheld_for_accreditation")
        return domain & Domain("id", "not in", held.ids) if held else domain
