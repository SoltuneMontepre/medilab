from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .assertions import assert_instance
from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT_DELIVER

RECEIVER = "Mai Thi Lan"


@tagged("post_install", "-at_install")
class TestTestReportDelivery(ReportCase):
    def deliver(self, report, person=None, received_by_name: str | None = RECEIVER, delivered_at=None):
        self.as_person(report, person or self.courier).action_record_delivery(received_by_name, delivered_at)

    def confirmation(self, report, person=None):
        """The confirmation that Record Delivery opens on the report, as the person sees it."""
        action = self.as_person(report, person or self.courier).action_open_delivery()
        self.assertEqual((action["res_model"], action["target"]), (MODEL_TEST_REPORT_DELIVER, "new"))
        wizards = self.as_person(self.env[MODEL_TEST_REPORT_DELIVER], person or self.courier)
        return wizards.with_context(action["context"]).create({})

    def test_an_issued_report_waits_for_delivery_until_it_is_recorded_with_when_and_by_whom(self):
        self.complete()
        self.sign()
        report = self.report()
        self.assertEqual((report.status, self.request.status), ("issued", "reported"))
        self.assertIn(report, self.waiting_for("to_deliver"))

        self.deliver(report)

        self.assertTrue(report.delivered_at)
        self.assertEqual(report.delivered_by_id, self.courier)
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertNotIn(report, self.waiting_for("to_deliver"))

    def test_a_report_sent_to_the_customer_cannot_be_delivered_again(self):
        self.complete()
        self.sign()
        report = self.report()
        self.deliver(report)
        delivered_at = report.delivered_at

        with self.assertRaises(UserError):
            self.deliver(report)

        self.assertEqual((report.status, report.delivered_at), ("delivered", delivered_at))

    def test_a_report_not_issued_cannot_be_delivered(self):
        self.complete()

        with self.assertRaises(UserError):
            self.deliver(self.report())
        self.assertFalse(self.report().delivered_at)
        self.assertEqual(self.request.status, "completed")

    def test_recording_a_delivery_needs_the_deliver_permission(self):
        self.complete()
        self.sign()

        with self.assertRaises(AccessError):
            self.deliver(self.report(), self.lab_head)

    def test_a_report_delivered_by_email_is_emailed_to_its_recipient(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan", "email": "lan.mai@anphu.example"})
        self.request.write({"delivery_method": "email", "report_recipient_id": recipient.id})
        self.complete()
        self.sign()
        report = self.report()

        self.deliver(report)

        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        message = self.delivery_messages(report)
        self.assertEqual(message.attachment_ids, report.attachment_id)
        self.assertEqual(message.notification_ids.res_partner_id, recipient)
        self.assertEqual(message.notification_ids.mail_mail_id.email_to, recipient.email)

    def test_a_report_handed_over_in_person_or_sent_by_post_is_recorded_without_an_email(self):
        self.request.write({"delivery_method": "in_person"})
        self.complete()
        self.sign()
        report = self.report()
        self.deliver(report)
        self.assertEqual((report.delivered_by_id, bool(report.delivered_at)), (self.courier, True))
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertFalse(self.delivery_messages(report))

    def test_a_report_sent_by_post_is_recorded_without_an_email(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan", "email": "lan.mai@anphu.example"})
        self.request.write(
            {"delivery_method": "post", "delivery_note": "12 Nguyen Hue", "report_recipient_id": recipient.id}
        )
        self.complete()
        self.sign()
        report = self.report()
        self.assertEqual(report.delivery_note, "12 Nguyen Hue")
        self.deliver(report)
        self.assertEqual((report.delivered_by_id, bool(report.delivered_at)), (self.courier, True))
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertFalse(self.delivery_messages(report))

    def test_a_report_delivered_by_email_without_an_address_is_not_recorded(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan"})
        self.request.write({"delivery_method": "email", "report_recipient_id": recipient.id})
        self.complete()
        self.sign()
        report = self.report()
        with self.assertRaises(UserError):
            self.deliver(report)
        self.assertFalse(report.delivered_at)
        self.assertEqual((report.status, self.request.status), ("issued", "reported"))

    def test_record_delivery_opens_a_confirmation_and_records_nothing_until_it_is_confirmed(self):
        self.complete()
        self.sign()
        report = self.report()

        confirmation = self.confirmation(report)

        self.assertEqual((report.status, self.request.status), ("issued", "reported"))
        self.assertEqual(confirmation.received_by_name, report.recipient_id.name)
        self.assertTrue(confirmation.delivered_at)
        confirmation.received_by_name = "Tran Van Binh"
        confirmation.action_confirm()
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertEqual((report.received_by_name, report.delivered_by_id), ("Tran Van Binh", self.courier))

    def test_a_delivery_records_who_received_the_report_and_when_it_was_handed_over(self):
        self.complete()
        self.sign()
        report = self.report()
        report.sudo().issued_at = fields.Datetime.now() - timedelta(hours=2)
        handed_over = fields.Datetime.now() - timedelta(minutes=30)

        self.deliver(report, received_by_name="  Tran Van Binh ", delivered_at=handed_over)

        self.assertEqual((report.received_by_name, report.delivered_at), ("Tran Van Binh", handed_over))

    def test_a_delivery_handed_over_is_refused_without_who_received_it(self):
        self.complete()
        self.sign()
        report = self.report()

        for received_by_name in (None, " "):
            with self.subTest(received_by_name=received_by_name), self.assertRaises(UserError):
                self.deliver(report, received_by_name=received_by_name)
        self.assertEqual((report.status, report.delivered_at), ("issued", False))

    def test_a_delivery_cannot_be_dated_in_the_future_or_before_the_report_was_issued(self):
        self.complete()
        self.sign()
        report = self.report()

        for moment in (
            fields.Datetime.now() + timedelta(days=1),
            assert_instance(report.issued_at, datetime) - timedelta(days=1),
        ):
            with self.subTest(moment=moment), self.assertRaises(UserError):
                self.deliver(report, delivered_at=moment)
        self.assertEqual((report.status, report.delivered_at), ("issued", False))

    def test_an_email_delivery_is_confirmed_with_the_address_it_goes_to_and_records_no_receiver(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan", "email": "lan.mai@anphu.example"})
        self.request.write({"delivery_method": "email", "report_recipient_id": recipient.id})
        self.complete()
        self.sign()
        report = self.report()

        confirmation = self.confirmation(report)

        self.assertEqual(confirmation.recipient_email, recipient.email)
        confirmation.action_confirm()
        self.assertEqual((report.status, report.received_by_name), ("delivered", False))
        self.assertTrue(self.delivery_messages(report))

    def test_only_a_person_who_delivers_reports_opens_the_confirmation_of_an_issued_report(self):
        self.complete()
        with self.assertRaises(UserError):
            self.confirmation(self.report())
        self.sign()
        with self.assertRaises(AccessError):
            self.confirmation(self.report(), self.lab_head)

    def delivery_messages(self, report):
        return self.env["mail.message"].search(
            [
                ("model", "=", report._name),
                ("res_id", "=", report.id),
                ("subtype_id", "=", self.env.ref("sol_laboratory.event_test_report_delivered").id),
            ]
        )
