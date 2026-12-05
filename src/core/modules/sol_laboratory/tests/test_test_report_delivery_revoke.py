from odoo.exceptions import UserError
from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT


@tagged("post_install", "-at_install")
class TestTestReportDeliveryRevoke(ChangeRequestCase):
    """The person who recorded a delivery revokes it until a next step builds on it: a change request raised on the
    report, or its replacement issued. An e-mailed report has reached its recipient and stays sent."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.other_courier = cls.create_person(
            "Bui Van Tam",
            login="tam.bui",
            permissions=("test_report.read.all", "test_report.deliver.all", "test_request.read.all"),
        )

    def delivered(self):
        self.complete()
        self.sign()
        report = self.report()
        self.as_person(report, self.courier).action_record_delivery("Mai Thi Lan")
        return report

    def revoke(self, report, person=None):
        self.as_person(report, person or self.courier).action_revoke_delivery()

    def revocable(self, report, person=None):
        return self.as_person(report, person or self.courier).delivery_revocable

    def test_the_person_who_recorded_a_delivery_revokes_it_and_the_report_waits_for_delivery_again(self):
        report = self.delivered()
        self.assertTrue(self.revocable(report))

        self.revoke(report)

        self.assertEqual((report.status, self.request.status), ("issued", "reported"))
        self.assertFalse(report.delivered_at or report.delivered_by_id or report.received_by_name)
        self.assertIn(report, self.waiting_for("to_deliver"))
        self.as_person(report, self.courier).action_record_delivery("Tran Van Binh")
        self.assertEqual((report.status, report.received_by_name), ("delivered", "Tran Van Binh"))

    def test_nobody_else_revokes_a_delivery(self):
        report = self.delivered()
        self.assertFalse(self.revocable(report, self.other_courier))

        with self.assertRaises(UserError):
            self.revoke(report, self.other_courier)
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))

    def test_a_change_request_on_the_report_ends_the_revoke(self):
        report = self.delivered()

        self.raise_on(report, person=self.courier, change="Reissue with the new registered name.", reason="Renamed.")

        self.assertFalse(self.revocable(report))
        with self.assertRaises(UserError):
            self.revoke(report)
        self.assertEqual(report.status, "delivered")

    def test_a_replaced_report_keeps_its_delivery(self):
        report = self.delivered()
        request = self.raise_on(report, person=self.courier, change="Reissue.", reason="Renamed.")
        self.sign(request)
        self.sign(self.env[MODEL_TEST_REPORT].browse(request.new_document_id))

        self.assertEqual(report.status, "replaced")
        with self.assertRaises(UserError):
            self.revoke(report)
        self.assertTrue(report.delivered_at)

    def test_an_emailed_report_cannot_be_revoked(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan", "email": "lan.mai@anphu.example"})
        self.request.write({"delivery_method": "email", "report_recipient_id": recipient.id})
        report = self.delivered()
        self.assertFalse(self.revocable(report))

        with self.assertRaises(UserError):
            self.revoke(report)
        self.assertEqual(report.status, "delivered")

    def test_a_report_not_sent_has_no_delivery_to_revoke(self):
        self.complete()
        self.sign()
        report = self.report()

        with self.assertRaises(UserError):
            self.revoke(report)
        self.assertEqual(report.status, "issued")
