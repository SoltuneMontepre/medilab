from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.laboratory_files import PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE,
    MODEL_TEST_REPORT,
    MODEL_TEST_REPORT_DELIVERY_START,
)
from odoo.addons.sol_laboratory.models.tasks.task_mobile import utc_datetime
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.mobile_documents import not_found

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportDeliveryMobileBase
else:
    TestReportDeliveryMobileBase = object

# The statuses of a report whose delivery Medilab Mobile shows: issued, and sent to the customer.
DELIVERY_STATUSES = ("issued", "delivered")


# Phiếu Kết Quả: what Medilab Mobile reads of the delivery of an issued report and does with it, as the web's report form
# and Start Delivery and Record Delivery forms do: starting, recording and revoking it.
class TestReportDeliveryMobile(models.Model, TestReportDeliveryMobileBase):
    _name = MODEL_TEST_REPORT
    _inherit = MODEL_TEST_REPORT

    @api.model
    def _mobile_delivery_report(self, report_id):
        """The report whose delivery the person may read: one they read when they see its delivery, or an issued or
        delivered one whose delivery they may start, as Sales start it from the order without reading reports. Any other
        is not found."""
        report = self.browse(report_id).exists()
        if not report:
            raise not_found(self.env)
        if report.has_access("read") and report._mobile_delivery_visible():
            return report
        if report.sudo().status in DELIVERY_STATUSES and report._may_start_delivery():
            return report
        raise not_found(self.env)

    def _mobile_delivery_visible(self):
        """Whether the person sees the report's delivery, which names the customer and the recipient: they read every
        test request, deliver reports or may start the report's delivery. A tester never sees it."""
        self.ensure_one()
        return (
            self.env[MODEL_SAMPLE]._customer_visible() or self._has_permission("deliver") or self._may_start_delivery()
        )

    def _mobile_delivery_or_none(self):
        """The report's delivery once it is issued or sent, for a person who sees it; None otherwise."""
        self.ensure_one()
        if self.sudo().status not in DELIVERY_STATUSES or not self._mobile_delivery_visible():
            return None
        return self._mobile_delivery()

    def _mobile_delivery(self):
        """The delivery of the report to the customer, as the Delivery group of the web's report form shows it, and the
        delivery buttons the person has. Its values are read with full rights, as the order shows them to Sales."""
        self.ensure_one()
        report = self.sudo()
        stages = dict(self._fields["delivery_stage"]._description_selection(self.env))
        methods = dict(self._fields["delivery_method"]._description_selection(self.env))
        may_start = self._may_start_delivery()
        waiting = report.status == "issued" and not report.delivery_started_at
        return {
            "report_id": self.id,
            "code": report.code or "",
            "request": report.request_id.code or "",
            "customer": report.request_id.customer_id.name or "",
            "stage": report.delivery_stage or None,
            "stage_label": stages.get(report.delivery_stage or "", ""),
            "method": report.delivery_method,
            "method_label": methods.get(report.delivery_method or "", ""),
            "note": report.delivery_note or "",
            "recipient": recipient_values(report.recipient_id) if report.recipient_id else None,
            "pickup_at": api_datetime(report.pickup_at),
            "started_at": api_datetime(report.delivery_started_at),
            "started_by": report.delivery_started_by_id.name or "",
            "posting_by": report.posting_by_id.name or "",
            "delivered_at": api_datetime(report.delivered_at),
            "delivered_by": report.delivered_by_id.name or "",
            "received_by": report.received_by_name or "",
            "waiting_days": report.waiting_days,
            "late": report.delivery_late,
            "start_refusal": self._start_delivery_refusal() if may_start and waiting else "",
            "actions": {
                "start_delivery": may_start and not self._start_delivery_refusal(),
                "record_delivery": self._mobile_can_record_delivery(),
                "revoke_delivery": self.delivery_revocable,
            },
        }

    def _mobile_can_record_delivery(self):
        """Record Delivery as the web's report form shows it; its computation reads the report, which Sales may not, so
        it runs on the report's values read with full rights."""
        self.ensure_one()
        self.sudo().read(["status", "delivery_started_at", "delivery_method"])
        return self.can_record_delivery

    def _mobile_delivery_start_form(self):
        """What the web's Start Delivery form opens with, once the person may start the delivery now: the method,
        recipient and postal address it proposes and the contacts the report may go to, the customer first."""
        self.ensure_one()
        self.action_open_delivery_start()
        wizards = self.env[MODEL_TEST_REPORT_DELIVERY_START].with_context(default_report_id=self.id)
        defaults = wizards.default_get(["report_id", "delivery_method", "recipient_id", "postal_address"])
        recipients = self._delivery_recipients()
        recipient_id = defaults.get("recipient_id")
        return {
            "method": defaults.get("delivery_method") or "in_person",
            "recipient_id": recipient_id if recipient_id in recipients.ids else None,
            "postal_address": defaults.get("postal_address") or "",
            "recipients": [recipient_values(recipient) for recipient in recipients],
        }

    def _delivery_recipients(self):
        """The contacts the report may go to, as the Start Delivery form offers them: the customer and its contacts,
        the customer first. Read with full rights, as Sales read them on the order."""
        self.ensure_one()
        customer = self.sudo().request_id.customer_id.partner_id.commercial_partner_id
        if not customer:
            return customer
        return customer | customer.search([("parent_id", "=", customer.id)], order="name, id")

    def _start_delivery_from_phone(self, body):
        """Start the delivery as the Start Delivery form does, to the customer or one of its contacts, with the postal
        address of a delivery by post and the pickup appointment of one in person."""
        self.ensure_one()
        recipient = self._delivery_recipients().filtered(lambda partner: partner.id == body["recipient_id"])
        if not recipient:
            raise UserError(self.env._("The report goes to the customer or one of its contacts."))
        method = body["method"]
        pickup_at = body.get("pickup_at")
        self._start_delivery(
            method,
            recipient,
            note=(body.get("postal_address") or "") if method == "post" else False,
            pickup_at=utc_datetime(pickup_at) if method == "in_person" and pickup_at else False,
        )

    def _record_delivery_from_phone(self, body):
        """Record the delivery as the Record Delivery form does, with who received the report and when, now when the
        phone gives no time."""
        self.ensure_one()
        if not self._has_permission("deliver"):
            raise LaboratoryFileError(PERMISSION_DENIED, self.env._("You may not record the delivery of reports."))
        delivered_at = body.get("delivered_at")
        self.action_record_delivery(body.get("received_by"), utc_datetime(delivered_at) if delivered_at else None)


def recipient_values(partner):
    """A contact the report goes to, as Medilab Mobile shows it, read with full rights: its name as the web's forms name
    it, its email address and whether the report can be emailed to it, its phone or its company's, and its address."""
    partner = partner.sudo()
    return {
        "id": partner.id,
        "name": partner.display_name or "",
        "email": partner.email or "",
        "emailable": bool(partner.email) and not partner.email_bounced,
        "phone": partner.phone or partner.parent_id.phone or "",
        "address": partner._display_address().strip(),
    }
