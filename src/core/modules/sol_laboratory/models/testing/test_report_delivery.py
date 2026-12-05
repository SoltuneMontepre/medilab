from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_DOCUMENT_LOCK,
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
    MODEL_TEST_REPORT,
    MODEL_TEST_REPORT_DELIVER,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TEST_REPORT_DELIVERED

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportBase
else:
    TestReportBase = object

# The delivery method whose recording e-mails the PDF to the recipient; nobody hands it over.
EMAIL = "email"


# Phiếu Kết Quả: sample delivery staff confirm its delivery, with who received it and when, and the person who recorded
# a delivery revokes it until a next step builds on it.
class TestReport(models.Model, TestReportBase):
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        # When the report was handed over or posted, or when it was e-mailed.
        delivered_at = fields.Datetime(readonly=True, copy=False)
        # Person who recorded the delivery.
        delivered_by_id = fields.Many2one(
            MODEL_PERSON, string="Delivered By", readonly=True, copy=False, ondelete="restrict"
        )
        # Who received the report handed over, or the addressee of one posted; empty for an e-mailed report.
        received_by_name = fields.Char(string="Receiver", readonly=True, copy=False)
        # True when the current person may revoke the report's delivery.
        delivery_revocable = fields.Boolean(compute="_compute_delivery_revocable")

    @api.depends("status", "delivered_by_id", "delivery_method")
    @api.depends_context("uid")
    def _compute_delivery_revocable(self):
        person = self.env[MODEL_PERSON]._current()
        for report in self:
            report.delivery_revocable = bool(person) and not report.sudo()._delivery_revoke_refusal(person)

    def action_open_delivery(self):
        """Open the confirmation that states what recording the delivery does and asks who received the report and
        when."""
        self.ensure_one()
        self._check_permission("deliver")
        self.sudo()._check_deliverable()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Record Delivery"),
            "res_model": MODEL_TEST_REPORT_DELIVER,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_report_id": self.id},
        }

    def action_record_delivery(self, received_by_name=None, delivered_at=None):
        """Record the delivery: who received a report handed over or posted, and when, now by default."""
        self._check_permission("deliver")
        # Sending the report by email is a long operation; a second click is refused while it runs.
        with self.env[MODEL_DOCUMENT_LOCK]._operation(self):
            self._record_delivery(received_by_name, delivered_at)

    def action_revoke_delivery(self):
        """The person who recorded the delivery takes it back: the report waits for delivery again."""
        self.ensure_one()
        self.check_access("read")
        person = self.env[MODEL_PERSON]._current()
        with self.env[MODEL_DOCUMENT_LOCK]._operation(self):
            report = self.sudo()
            refusal = report._delivery_revoke_refusal(person)
            if refusal:
                raise UserError(refusal)
            report.write(
                {"status": "issued", "delivered_at": False, "delivered_by_id": False, "received_by_name": False}
            )
            report.request_id.filtered(lambda request: request.status == "delivered")._set_status("reported")

    def _check_deliverable(self):
        """Refuse a report that cannot be delivered now."""
        for report in self:
            if report.status != "issued":
                raise UserError(
                    self.env._("Only an issued report not delivered yet can be delivered: %s", report.display_name)
                )
            if not report.attachment_id:
                raise UserError(
                    self.env._("The PDF of %s waits for its digital signature; deliver it once signed.", report.code)
                )
            recipient = report.recipient_id
            if report.delivery_method == EMAIL and (not recipient.email or recipient.email_bounced):
                raise UserError(self.env._("%s has no email address to send the report to.", recipient.display_name))

    def _record_delivery(self, received_by_name=None, delivered_at=None):
        person = self.env[MODEL_PERSON]._current()
        if not person:
            raise UserError(self.env._("Only a person can record a delivery."))
        reports = self.sudo()
        reports._check_deliverable()
        now = fields.Datetime.now()
        received_by_name = (received_by_name or "").strip()
        delivered_at = fields.Datetime.to_datetime(delivered_at) or now
        for report in reports.filtered(lambda report: report.delivery_method != EMAIL):
            if not received_by_name:
                raise UserError(self.env._("Enter who received %s.", report.code))
            if delivered_at > now:
                raise UserError(self.env._("A delivery cannot be recorded for a time still to come."))
            if report.issued_at and delivered_at < report.issued_at:
                raise UserError(self.env._("%s cannot have been delivered before it was issued.", report.code))
        for report in reports:
            emailed = report.delivery_method == EMAIL
            report.write(
                {
                    "status": "delivered",
                    "delivered_at": now if emailed else delivered_at,
                    "delivered_by_id": person.id,
                    "received_by_name": False if emailed else received_by_name,
                }
            )
        reports.request_id.filtered(lambda request: request.status == "reported")._set_status("delivered")
        for report in reports.filtered(lambda report: report.delivery_method == EMAIL):
            recipient = report.recipient_id
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_TEST_REPORT_DELIVERED,
                report,
                f"test_report:{report.id}:delivered",
                lambda env, report=report: env._("Test report %s is attached.", report.code),
                subject=report.code,
                partners=recipient,
                attachments=report.attachment_id,
            )

    def _delivery_revoke_refusal(self, person):
        """Why the person cannot revoke the report's delivery, or None when they can: only the person who recorded
        it, until a change request builds on it; an e-mailed report has reached its recipient."""
        self.ensure_one()
        if self.status != "delivered":
            return self.env._("%s is not sent to the customer; there is no delivery to revoke.", self.display_name)
        if self.delivered_by_id != person:
            return self.env._("Only the person who recorded the delivery of %s can revoke it.", self.code)
        if self.delivery_method == EMAIL:
            return self.env._("%s was emailed to its recipient; its delivery cannot be revoked.", self.code)
        if self.env[MODEL_CHANGE_REQUEST].search_count(
            [("document_model", "=", self._name), ("document_id", "=", self.id)], limit=1
        ):
            return self.env._("A change request was raised on %s; its delivery can no longer be revoked.", self.code)
        return None
