import io

from odoo.tests import tagged

from .sales_delivery_case import SalesDeliveryCase
from odoo.addons.sol_laboratory.constants.laboratory_files import NOT_FOUND, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.tests.laboratory_files_case import PASSWORD
from odoo.addons.sol_laboratory.tests.mobile_phones import PhoneCalls


@tagged("post_install", "-at_install")
class TestReportDeliverySalesMobile(SalesDeliveryCase, PhoneCalls):
    """Phan Thi Thu starts the delivery of the order's issued report on Medilab Mobile without reading reports, from
    the task that waits for her; Do Van Nam, who sells other orders, finds nothing."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for person in (cls.salesperson, cls.other_salesperson, cls.courier):
            person.user_id.password = PASSWORD

    def setUp(self):
        super().setUp()

        def pre_render(printing, report_ref, res_ids=None, data=None):
            res_id = res_ids if isinstance(res_ids, int) else (res_ids or [False])[0]
            html, _type = printing._render_qweb_html(report_ref, docids=res_ids, data=data)
            return {res_id: {"stream": io.BytesIO(b"%PDF-1.7\n" + html), "attachment": None}}, "pdf"

        self.patch(type(self.env["ir.actions.report"]), "_pre_render_qweb_pdf", pre_render)

    def delivery(self, person, report, action="", body=None):
        path = f"/test-reports/{report.id}/delivery{action}"
        return self.on_phone(person, "POST" if body is not None else "GET", path, body)

    def test_the_salesperson_opens_the_delivery_from_her_task_and_emails_the_report(self):
        report = self.issue()
        task = self.report_tasks(report, "start_delivery", status="assigned")

        document = self.answered(self.on_phone(self.salesperson, "GET", f"/tasks/{task.id}"))["document"]
        delivery = self.answered(self.delivery(self.salesperson, report))
        form = self.answered(self.delivery(self.salesperson, report, "/start"))

        self.assertEqual((document["model"], document["id"]), (MODEL_TEST_REPORT, report.id))
        self.assertEqual(document["screen"], "report_delivery")
        self.assertEqual((delivery["code"], delivery["stage"]), (report.code, "waiting"))
        self.assertEqual(
            delivery["actions"], {"start_delivery": True, "record_delivery": False, "revoke_delivery": False}
        )
        self.assertIn(self.contact.id, [recipient["id"] for recipient in form["recipients"]])
        self.assertApiRefused(NOT_FOUND, self.on_phone(self.salesperson, "GET", f"/test-reports/{report.id}"))

        sent = self.answered(
            self.delivery(self.salesperson, report, "/start", {"method": "email", "recipient_id": self.contact.id})
        )

        self.assertEqual(
            (sent["stage"], sent["delivered_by"], sent["started_by"]), ("sent", "Phan Thi Thu", "Phan Thi Thu")
        )
        self.env.invalidate_all()
        self.assertEqual((report.status, self.request.report_recipient_id), ("delivered", self.contact))
        self.assertApiRefused(
            PERMISSION_DENIED, self.delivery(self.salesperson, report, "/record", {"received_by": "Mai Thi Lan"})
        )

    def test_another_salesperson_finds_nothing(self):
        report = self.issue()

        self.assertApiRefused(NOT_FOUND, self.delivery(self.other_salesperson, report))
        self.assertApiRefused(NOT_FOUND, self.delivery(self.other_salesperson, report, "/start"))
        self.assertApiRefused(
            NOT_FOUND,
            self.delivery(
                self.other_salesperson, report, "/start", {"method": "email", "recipient_id": self.contact.id}
            ),
        )

    def test_a_report_held_for_payment_says_why_it_cannot_start(self):
        self.order.on_credit = False
        report = self.issue()

        delivery = self.answered(self.delivery(self.salesperson, report))
        courier_view = self.answered(self.delivery(self.courier, report))

        self.assertEqual((delivery["stage"], delivery["stage_label"]), ("held", "Held for Payment"))
        self.assertIn("paid in full", delivery["start_refusal"])
        self.assertFalse(delivery["actions"]["start_delivery"])
        # The laboratory does not start the delivery of an order's report, so it is told no reason.
        self.assertEqual(courier_view["start_refusal"], "")
        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.salesperson, report, "/start"))
        self.assertApiRefused(
            ACTION_REFUSED,
            self.delivery(self.salesperson, report, "/start", {"method": "in_person", "recipient_id": self.contact.id}),
        )
