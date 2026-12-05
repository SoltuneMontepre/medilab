import ast
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_PERMISSION, MODEL_ROLE, MODEL_TEST_REPORT_DELIVERY_START
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.report_case import ReportCase

TO_DELIVER_EVENT = "sol_laboratory.event_test_report_to_deliver"
# Each salesperson reads every order and edits their own.
SALES_PERMISSIONS = ("order.read.all", "order.edit.own")


@tagged("post_install", "-at_install")
class TestReportDeliverySales(ReportCase):
    """The lead request comes from an order of 1,000,000 VND that Phan Thi Thu sells, paid in full. Sales start the
    delivery of its issued report; sample delivery staff hand it over or post it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sales_role = cls.env[MODEL_ROLE].create({"name": "Sales", "code": "qa_sales"})
        cls.env.ref("sol_laboratory.task_type_report_delivery").role_id = cls.sales_role
        cls.salesperson = cls.create_person("Phan Thi Thu", login="thu.phan", roles=cls.sales_role)
        cls.other_salesperson = cls.create_person("Do Van Nam", login="nam.do", roles=cls.sales_role)
        permissions = cls.env[MODEL_PERMISSION].search([("code", "in", SALES_PERMISSIONS)])
        (cls.salesperson | cls.other_salesperson).permission_ids = permissions
        cls.contact = cls.env["res.partner"].create(
            {"name": "Bui Thi Mai", "parent_id": cls.customer.partner_id.id, "email": "mai@anphu.example"}
        )
        product = cls.env["product.product"].create(
            {"name": "Lead test", "type": "service", "invoice_policy": "order", "list_price": 1_000_000}
        )
        cls.order = cls.env[MODEL_SALE_ORDER].create(
            {
                "partner_id": cls.contact.id,
                "customer_id": cls.customer.partner_id.id,
                "source": "sales",
                "state": "sale",
                "order_status": "confirmed",
                "on_credit": True,
                "user_id": cls.salesperson.user_id.id,
                "test_request_id": cls.request.id,
                "order_line": [(0, 0, {"product_id": product.id, "price_unit": 1_000_000, "tax_ids": False})],
            }
        )

    def issue(self):
        self.complete()
        self.sign()
        return self.report()

    def start_from_order(self, method, person=None, **values):
        """Open Start report delivery on the order as the person and start it with the values given."""
        order = self.as_person(self.order, person or self.salesperson)
        action = order.action_start_report_delivery()
        wizard = (
            self.env[MODEL_TEST_REPORT_DELIVERY_START]
            .with_user(order.env.user)
            .with_context(**action["context"])
            .create({"delivery_method": method, **values})
        )
        return wizard.action_start()

    def test_issuing_notifies_the_salesperson_once_and_gives_them_the_delivery_task(self):
        report = self.issue()

        task = self.report_tasks(report, "start_delivery", status="assigned")
        self.assertEqual(task.assignee_id, self.salesperson)
        notices = self.env["mail.message"].search(
            [("subtype_id", "=", self.env.ref(TO_DELIVER_EVENT).id), ("model", "=", MODEL_SALE_ORDER)]
        )
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices.res_id, self.order.id)
        self.assertEqual(notices.notification_ids.res_partner_id, self.salesperson.user_id.partner_id)
        action = self.as_person(task, self.salesperson).action_open_document()
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_SALE_ORDER, self.order.id))

    def test_an_order_without_a_salesperson_puts_the_task_in_the_sales_queue(self):
        self.order.user_id = False

        report = self.issue()

        task = self.report_tasks(report, "start_delivery")
        self.assertFalse(task.assignee_id)
        self.assertEqual(task.type_id.role_id, self.sales_role)
        notice = self.env["mail.message"].search([("subtype_id", "=", self.env.ref(TO_DELIVER_EVENT).id)])
        self.assertEqual(
            notice.notification_ids.res_partner_id,
            (self.salesperson | self.other_salesperson).user_id.partner_id,
        )

    def test_the_laboratory_cannot_start_a_delivery(self):
        report = self.issue()

        self.assertFalse(self.as_person(report, self.courier).can_start_delivery)
        with self.assertRaises(UserError):
            self.start_delivery(report, self.courier)
        self.assertFalse(report.delivery_started_at)

    def test_another_salesperson_cannot_start_the_delivery(self):
        self.issue()

        self.assertFalse(self.as_person(self.order, self.other_salesperson).can_start_report_delivery)
        with self.assertRaises(UserError):
            self.start_from_order("in_person", self.other_salesperson, recipient_id=self.contact.id)

    def test_the_salesperson_starts_an_email_delivery_from_the_order(self):
        report = self.issue()
        self.assertTrue(self.as_person(self.order, self.salesperson).can_start_report_delivery)
        self.assertEqual(self.order.report_delivery_stage, "waiting")

        self.start_from_order("email", recipient_id=self.contact.id)

        self.assertEqual((report.status, report.delivered_by_id), ("delivered", self.salesperson))
        self.assertEqual(self.request.report_recipient_id, self.contact)
        self.order.invalidate_recordset()
        self.assertEqual((self.order.report_delivery_stage, self.order.result_status), ("sent", "delivered"))
        self.assertFalse(self.as_person(self.order, self.salesperson).can_start_report_delivery)
        self.assertFalse(self.report_tasks(report, "post"))
        self.assertEqual(self.report_tasks(report, "start_delivery", status="done").assignee_id, self.salesperson)

    def test_the_salesperson_starts_a_postal_delivery_that_sample_delivery_staff_post(self):
        report = self.issue()

        self.start_from_order("post", recipient_id=self.contact.id, postal_address="12 Nguyen Hue, Ho Chi Minh City")

        task = self.report_tasks(report, "post")
        self.assertEqual(len(task), 1)
        self.order.invalidate_recordset()
        self.assertEqual(self.order.report_delivery_stage, "posting")
        self.as_person(task, self.courier).action_claim()
        self.as_person(report, self.courier).action_record_delivery("Mai Thi Lan")
        self.assertEqual((report.status, report.delivered_by_id), ("delivered", self.courier))

    def test_the_salesperson_sets_a_pickup_appointment(self):
        report = self.issue()
        appointment = fields.Datetime.now() + timedelta(days=2)

        self.start_from_order("in_person", recipient_id=self.contact.id, pickup_at=appointment)

        self.order.invalidate_recordset()
        self.assertEqual((self.order.report_delivery_stage, self.order.report_pickup_at), ("pickup", appointment))
        self.assertEqual(report.delivery_started_by_id, self.salesperson)
        self.assertFalse(self.report_tasks(report, "post"))

    def test_a_report_held_for_payment_cannot_be_started(self):
        self.order.on_credit = False
        report = self.issue()
        self.assertTrue(report.withheld_for_payment)

        self.assertEqual(self.order.report_delivery_stage, "held")
        self.assertFalse(self.as_person(self.order, self.salesperson).can_start_report_delivery)
        with self.assertRaisesRegex(UserError, "paid in full"):
            self.start_from_order("in_person", recipient_id=self.contact.id)

    def test_sales_list_every_issued_report_until_it_is_sent_and_flag_the_late_ones(self):
        report = self.issue()
        listed = self.listed()
        self.assertIn(self.order, listed)
        self.assertNotIn(self.order, listed.filtered_domain([("report_delivery_late", "=", True)]))

        report.sudo().issued_at = fields.Datetime.now() - timedelta(days=10)
        self.order.invalidate_recordset()

        self.assertTrue(self.order.report_delivery_late)
        self.assertEqual(self.order.report_waiting_days, 10)
        self.assertIn(self.order, self.env[MODEL_SALE_ORDER].search([("report_delivery_late", "=", True)]))
        self.start_from_order("email", recipient_id=self.contact.id)
        self.assertNotIn(self.order, self.listed())

    def listed(self):
        action = self.env.ref("sol_commerce.action_medilab_sale_order_report_delivery")
        return self.as_person(self.env[MODEL_SALE_ORDER], self.salesperson).search(
            ast.literal_eval(assert_instance(action.domain, str))
        )
