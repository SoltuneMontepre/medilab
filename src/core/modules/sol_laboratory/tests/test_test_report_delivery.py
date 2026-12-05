from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT_DELIVERY


@tagged("post_install", "-at_install")
class TestTestReportDelivery(ReportCase):
    def deliver(self, report, person=None):
        self.as_person(report, person or self.courier).action_record_delivery()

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

    def in_person_report(self):
        self.request.write({"delivery_method": "in_person"})
        self.complete()
        self.sign()
        return self.report()

    def confirm(self, report, person=None, **values):
        """Record the report's delivery through the confirmation Record Delivery opens."""
        person = person or self.courier
        action = self.as_person(report, person).action_open_delivery()
        dialog = self.env[action["res_model"]].with_user(person.user_id).with_context(action["context"])
        return dialog.create(values).action_confirm()

    def test_record_delivery_opens_a_confirmation_and_records_nothing_until_it_is_confirmed(self):
        report = self.in_person_report()

        action = self.as_person(report, self.courier).action_open_delivery()

        self.assertEqual((action["res_model"], action["target"]), (MODEL_TEST_REPORT_DELIVERY, "new"))
        self.assertEqual(action["context"]["default_report_id"], report.id)
        self.assertEqual((report.status, report.delivered_at), ("issued", False))
        with self.assertRaises(AccessError):
            self.as_person(report, self.lab_head).action_open_delivery()

    def test_a_delivery_in_person_records_who_received_the_report_and_when(self):
        report = self.in_person_report()
        handed = report.issued_at

        self.confirm(report, received_by="Mai Thi Lan", delivered_at=handed)

        self.assertEqual((report.received_by, report.delivered_at), ("Mai Thi Lan", handed))
        self.assertEqual(
            (report.delivered_by_id, report.status, self.request.status), (self.courier, "delivered", "delivered")
        )

    def test_a_delivery_in_person_needs_who_received_it_and_a_time_from_its_issue_to_now(self):
        report = self.in_person_report()
        now = fields.Datetime.now()

        for values in (
            {"received_by": " ", "delivered_at": now},
            {"received_by": "Mai Thi Lan", "delivered_at": now + timedelta(hours=1)},
            {"received_by": "Mai Thi Lan", "delivered_at": report.issued_at - timedelta(hours=1)},
        ):
            with self.subTest(values=values), self.assertRaises(UserError):
                self.confirm(report, **values)
        self.assertEqual((report.status, report.delivered_at), ("issued", False))

    def test_whoever_recorded_a_delivery_in_person_revokes_it_and_the_report_waits_for_delivery_again(self):
        report = self.in_person_report()
        self.confirm(report, received_by="Mai Thi Lan", delivered_at=report.issued_at)
        self.assertTrue(self.as_person(report, self.courier).can_revoke_delivery)
        self.assertFalse(self.as_person(report, self.lab_head).can_revoke_delivery)
        with self.assertRaises((AccessError, UserError)):
            self.as_person(report, self.lab_head).action_revoke_delivery()

        self.as_person(report, self.courier).action_revoke_delivery()

        self.assertEqual((report.status, self.request.status), ("issued", "reported"))
        self.assertEqual(
            (report.delivered_at, report.delivered_by_id, report.received_by),
            (False, report.delivered_by_id.browse(), False),
        )
        self.assertIn(report, self.waiting_for("to_deliver"))

    def test_a_report_emailed_to_its_recipient_cannot_be_revoked(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan", "email": "lan.mai@anphu.example"})
        self.request.write({"delivery_method": "email", "report_recipient_id": recipient.id})
        self.complete()
        self.sign()
        report = self.report()
        self.confirm(report)

        self.assertFalse(self.as_person(report, self.courier).can_revoke_delivery)
        with self.assertRaises(UserError):
            self.as_person(report, self.courier).action_revoke_delivery()
        self.assertEqual(report.status, "delivered")

    def delivery_messages(self, report):
        return self.env["mail.message"].search(
            [
                ("model", "=", report._name),
                ("res_id", "=", report.id),
                ("subtype_id", "=", self.env.ref("sol_laboratory.event_test_report_delivered").id),
            ]
        )
