from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .assertions import assert_instance
from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.jobs import TEST_REPORT_PICKUP_REMINDER_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ROLE,
    MODEL_SCHEDULED_JOB,
    MODEL_TEST_REPORT,
    MODEL_TEST_REPORT_DELIVER,
)

RECEIVER = "Mai Thi Lan"

EVENTS = {
    "delivered": "sol_laboratory.event_test_report_delivered",
    "to_deliver": "sol_laboratory.event_test_report_to_deliver",
    "pickup": "sol_laboratory.event_test_report_pickup",
    "pickup_expected": "sol_laboratory.event_test_report_pickup_expected",
}


@tagged("post_install", "-at_install")
class TestTestReportDelivery(ReportCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Sales, who start deliveries, and sample delivery staff, who post reports, hold the roles the delivery tasks
        # go to.
        cls.sales_role = cls.env[MODEL_ROLE].create({"name": "Sales", "code": "qa_sales"})
        cls.staff_role = cls.posting_role
        cls.env.ref("sol_laboratory.task_type_report_delivery").role_id = cls.sales_role
        cls.salesperson = cls.create_person("Phan Thi Thu", login="thu.phan", roles=cls.sales_role)
        cls.second_courier = cls.create_person(
            "Bui Van Tam", login="tam.bui", permissions=("test_report.read.all", "test_report.deliver.all")
        )
        cls.second_courier.role_ids = [Command.link(cls.staff_role.id)]

    def issue(self, **request_values):
        if request_values:
            self.request.write(request_values)
        self.complete()
        self.sign()
        return self.report()

    def deliver(self, report, person=None, received_by_name: str | None = RECEIVER, delivered_at=None):
        self.as_person(report, person or self.courier).action_record_delivery(received_by_name, delivered_at)

    def confirmation(self, report, person=None):
        """The confirmation that Record Delivery opens on the report, as the person sees it."""
        action = self.as_person(report, person or self.courier).action_open_delivery()
        self.assertEqual((action["res_model"], action["target"]), (MODEL_TEST_REPORT_DELIVER, "new"))
        wizards = self.as_person(self.env[MODEL_TEST_REPORT_DELIVER], person or self.courier)
        return wizards.with_context(action["context"]).create({})

    def started(self):
        """An issued report whose delivery in person is started."""
        report = self.issue()
        self.start_delivery(report)
        return report

    def messages(self, report, event):
        return self.env["mail.message"].search(
            [
                ("model", "=", report._name),
                ("res_id", "=", report.id),
                ("subtype_id", "=", self.env.ref(EVENTS[event]).id),
            ]
        )

    def test_an_issued_report_waits_for_its_delivery_to_start_before_staff_see_it(self):
        report = self.issue()
        self.assertEqual((report.status, report.delivery_stage), ("issued", "waiting"))
        self.assertNotIn(report, self.waiting_for("to_deliver"))
        with self.assertRaises(UserError):
            self.deliver(report)

        self.start_delivery(report)

        self.assertEqual(report.delivery_stage, "pickup")
        self.assertEqual((report.delivery_started_by_id, bool(report.delivery_started_at)), (self.courier, True))
        self.assertIn(report, self.waiting_for("to_deliver"))

    def test_issuing_a_report_gives_sales_one_delivery_task_and_notice(self):
        report = self.issue()

        task = self.report_tasks(report, "start_delivery")
        self.assertEqual(len(task), 1)
        self.assertEqual((task.status, task.type_id.role_id), ("open", self.sales_role))
        notice = self.messages(report, "to_deliver")
        self.assertEqual(len(notice), 1)
        self.assertIn(self.salesperson.user_id.partner_id, notice.notification_ids.res_partner_id)

        self.start_delivery(report)

        self.assertEqual(task.status, "done")

    def test_a_started_delivery_is_recorded_with_when_and_by_whom(self):
        report = self.issue()
        self.start_delivery(report)

        self.deliver(report)

        self.assertTrue(report.delivered_at)
        self.assertEqual(report.delivered_by_id, self.courier)
        self.assertEqual(
            (report.status, self.request.status, report.delivery_stage), ("delivered", "delivered", "sent")
        )
        self.assertNotIn(report, self.waiting_for("to_deliver"))
        self.assertFalse(self.messages(report, "delivered"))

    def test_a_report_sent_to_the_customer_cannot_be_delivered_or_started_again(self):
        report = self.issue()
        self.start_delivery(report)
        self.deliver(report)
        delivered_at = report.delivered_at

        with self.assertRaises(UserError):
            self.deliver(report)
        with self.assertRaises(UserError):
            self.start_delivery(report)

        self.assertEqual((report.status, report.delivered_at), ("delivered", delivered_at))

    def test_a_report_not_issued_cannot_be_started_or_delivered(self):
        self.complete()

        with self.assertRaises(UserError):
            self.start_delivery(self.report())
        with self.assertRaises(UserError):
            self.deliver(self.report())
        self.assertFalse(self.report().delivered_at)
        self.assertEqual(self.request.status, "completed")

    def test_starting_and_recording_a_delivery_need_the_deliver_permission(self):
        report = self.issue()

        with self.assertRaises(UserError):
            self.start_delivery(report, person=self.lab_head)
        self.assertFalse(self.as_person(report, self.lab_head).can_start_delivery)
        self.start_delivery(report)
        with self.assertRaises(AccessError):
            self.deliver(report, self.lab_head)

    def test_starting_an_email_delivery_emails_the_report_and_marks_it_sent(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan", "email": "lan.mai@anphu.example"})
        report = self.issue()

        self.start_delivery(report, method="email", recipient=recipient)

        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertEqual((report.delivered_by_id, self.request.report_recipient_id), (self.courier, recipient))
        message = self.messages(report, "delivered")
        self.assertEqual(message.attachment_ids, report.attachment_id)
        self.assertEqual(message.notification_ids.res_partner_id, recipient)
        self.assertEqual(message.notification_ids.mail_mail_id.email_to, recipient.email)
        self.assertFalse(self.report_tasks(report, "post"))

    def test_an_email_delivery_to_a_recipient_without_an_address_is_refused(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan"})
        report = self.issue()

        with self.assertRaises(UserError):
            self.start_delivery(report, method="email", recipient=recipient)

        self.assertFalse(report.delivery_started_at)
        self.assertEqual((report.status, self.request.status), ("issued", "reported"))

    def test_only_a_postal_delivery_creates_a_task_for_sample_delivery_staff(self):
        in_person = self.issue()
        self.start_delivery(in_person)
        self.assertFalse(self.report_tasks(in_person, "post"))

    def test_a_postal_delivery_is_recorded_only_by_whoever_claimed_its_posting_task(self):
        report = self.issue()
        self.as_person(report, self.courier)._start_delivery(
            "post", self.customer.partner_id, note="12 Nguyen Hue, Ho Chi Minh City"
        )
        task = self.report_tasks(report, "post")
        self.assertEqual((len(task), task.type_id.role_id), (1, self.staff_role))
        self.assertIn("12 Nguyen Hue", task.note)
        self.assertEqual(
            (self.request.delivery_method, self.request.delivery_note), ("post", "12 Nguyen Hue, Ho Chi Minh City")
        )
        self.assertIn(report, self.waiting_for("to_deliver"))
        with self.assertRaises(UserError):
            self.deliver(report)

        self.as_person(task, self.second_courier).action_claim()
        self.assertEqual(report.posting_by_id, self.second_courier)
        self.assertFalse(self.as_person(report, self.courier).can_record_delivery)
        with self.assertRaises(UserError):
            self.deliver(report)
        self.deliver(report, self.second_courier)

        self.assertEqual(
            (report.status, report.delivered_by_id, task.status), ("delivered", self.second_courier, "done")
        )

    def test_a_postal_delivery_needs_an_address(self):
        report = self.issue()
        with self.assertRaises(UserError):
            self.as_person(report, self.courier)._start_delivery("post", self.customer.partner_id, note=" ")
        self.assertFalse(report.delivery_started_at)

    def test_a_pickup_appointment_notifies_and_reminds_the_customer_and_the_laboratory(self):
        customer = self.env["res.partner"].create({"name": "Mai Thi Lan", "email": "lan.mai@anphu.example"})
        report = self.issue()
        appointment = fields.Datetime.now() + timedelta(days=2)

        self.start_delivery(report, recipient=customer, pickup_at=appointment)

        self.assertEqual(report.pickup_at, appointment)
        staff = self.courier.user_id.partner_id | self.second_courier.user_id.partner_id
        self.assertEqual(self.messages(report, "pickup").notification_ids.res_partner_id, customer)
        self.assertEqual(self.messages(report, "pickup_expected").notification_ids.res_partner_id, staff)
        self.remind()
        self.assertEqual(len(self.messages(report, "pickup")), 1)

        with patch.object(fields.Datetime, "now", return_value=appointment - timedelta(hours=23)):
            self.remind()
        self.remind()

        self.assertTrue(report.pickup_reminded)
        self.assertEqual(len(self.messages(report, "pickup")), 2)
        self.assertEqual(len(self.messages(report, "pickup_expected")), 2)

    def test_a_pickup_without_an_appointment_tells_the_customer_and_reminds_nobody(self):
        report = self.issue()

        self.start_delivery(report)
        with patch.object(fields.Datetime, "now", return_value=fields.Datetime.now() + timedelta(days=3)):
            self.remind()

        self.assertEqual(len(self.messages(report, "pickup")), 1)
        self.assertFalse(self.messages(report, "pickup_expected"))

    def test_a_pickup_appointment_in_the_past_is_refused(self):
        report = self.issue()
        with self.assertRaises(UserError):
            self.start_delivery(report, pickup_at=fields.Datetime.now() - timedelta(hours=1))
        self.assertFalse(report.delivery_started_at)

    def test_a_report_waiting_longer_than_the_setting_is_flagged_late(self):
        report = self.issue()
        self.env["ir.config_parameter"].sudo().set_int("sol_laboratory.report_delivery_late_days", 3)
        self.assertFalse(report.delivery_late)

        report.sudo().issued_at = fields.Datetime.now() - timedelta(days=4)
        report.invalidate_recordset(["waiting_days", "delivery_late"])

        self.assertEqual(report.waiting_days, 4)
        self.assertTrue(report.delivery_late)
        late = self.env[MODEL_TEST_REPORT].search([("delivery_late", "=", True)])
        self.assertIn(report, late)
        self.start_delivery(report)
        self.deliver(report)
        self.assertNotIn(report, self.env[MODEL_TEST_REPORT].search([("delivery_late", "=", True)]))

    def test_record_delivery_opens_a_confirmation_and_records_nothing_until_it_is_confirmed(self):
        report = self.started()

        confirmation = self.confirmation(report)

        self.assertEqual((report.status, self.request.status), ("issued", "reported"))
        self.assertEqual(confirmation.received_by_name, report.recipient_id.name)
        self.assertTrue(confirmation.delivered_at)
        confirmation.received_by_name = "Tran Van Binh"
        confirmation.action_confirm()
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertEqual((report.received_by_name, report.delivered_by_id), ("Tran Van Binh", self.courier))

    def test_a_delivery_records_who_received_the_report_and_when_it_was_handed_over(self):
        report = self.started()
        report.sudo().issued_at = fields.Datetime.now() - timedelta(hours=2)
        handed_over = fields.Datetime.now() - timedelta(minutes=30)

        self.deliver(report, received_by_name="  Tran Van Binh ", delivered_at=handed_over)

        self.assertEqual((report.received_by_name, report.delivered_at), ("Tran Van Binh", handed_over))

    def test_a_delivery_handed_over_is_refused_without_who_received_it(self):
        report = self.started()

        for received_by_name in (None, " "):
            with self.subTest(received_by_name=received_by_name), self.assertRaises(UserError):
                self.deliver(report, received_by_name=received_by_name)
        self.assertEqual((report.status, report.delivered_at), ("issued", False))

    def test_a_delivery_cannot_be_dated_in_the_future_or_before_the_report_was_issued(self):
        report = self.started()

        for moment in (
            fields.Datetime.now() + timedelta(days=1),
            assert_instance(report.issued_at, datetime) - timedelta(days=1),
        ):
            with self.subTest(moment=moment), self.assertRaises(UserError):
                self.deliver(report, delivered_at=moment)
        self.assertEqual((report.status, report.delivered_at), ("issued", False))

    def test_only_a_person_who_delivers_reports_opens_the_confirmation_of_a_started_delivery(self):
        self.complete()
        with self.assertRaises(UserError):
            self.confirmation(self.report())
        self.sign()
        with self.assertRaises(UserError):
            self.confirmation(self.report())
        self.start_delivery(self.report())
        with self.assertRaises(AccessError):
            self.confirmation(self.report(), self.lab_head)

    def test_a_revoked_postal_delivery_goes_back_to_whoever_claimed_its_posting_task(self):
        report = self.issue()
        self.as_person(report, self.courier)._start_delivery(
            "post", self.customer.partner_id, note="12 Nguyen Hue, Ho Chi Minh City"
        )
        task = self.report_tasks(report, "post")
        self.as_person(task, self.second_courier).action_claim()
        self.deliver(report, self.second_courier)
        self.assertEqual(task.status, "done")

        self.as_person(report, self.second_courier).action_revoke_delivery()

        self.assertEqual((report.status, report.delivery_stage), ("issued", "posting"))
        self.assertEqual(
            (task.status, task.assignee_id, report.posting_by_id),
            ("assigned", self.second_courier, self.second_courier),
        )
        self.assertTrue(self.as_person(report, self.second_courier).can_record_delivery)
        self.deliver(report, self.second_courier)
        self.assertEqual((report.status, task.status), ("delivered", "done"))

    def remind(self):
        self.env[MODEL_SCHEDULED_JOB]._run_key(TEST_REPORT_PICKUP_REMINDER_JOB)
