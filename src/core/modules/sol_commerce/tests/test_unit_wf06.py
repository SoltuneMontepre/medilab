import re

from odoo.exceptions import UserError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import html2plaintext

from odoo.addons.sol_commerce.constants.models import MODEL_NOTIFICATION_CONTACT, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.notifications import EVENT_RESULT_RELEASED
from odoo.addons.sol_commerce.tests.report_delivery_case import start_as_sales
from odoo.addons.sol_laboratory.constants.models import MODEL_NOTIFICATION_PREFERENCE
from odoo.addons.sol_laboratory.constants.notifications import CHANNEL_EMAIL, CHANNEL_POPUP
from odoo.addons.sol_laboratory.constants.settings import DIGITAL_SIGNING_PARAMETER
from odoo.addons.sol_laboratory.tests.report_case import ReportCase

DELIVERED_EVENT = "sol_laboratory.event_test_report_delivered"
SAVED = "Your preferences are saved. They apply to future notifications."


@tagged("post_install", "-at_install")
class TestUnitWf06(HttpCase, ReportCase):
    """The order of 1,000,000 VND of the lead request is confirmed with nothing paid. Its business customer has two
    contacts, Phạm Thị Hoa, who signs in to the portal, and Lê Văn Khoa. Digital signing is off."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        business = cls.customer.partner_id
        business.is_company = True
        cls.hoa = cls.env["res.partner"].create(
            {"name": "Phạm Thị Hoa", "parent_id": business.id, "type": "contact", "email": "hoa@anphu.example"}
        )
        cls.khoa = cls.env["res.partner"].create(
            {"name": "Lê Văn Khoa", "parent_id": business.id, "type": "contact", "email": "khoa@anphu.example"}
        )
        cls.hoa_user = new_test_user(cls.env, "hoa.wf06", groups="base.group_portal", partner_id=cls.hoa.id)
        cls.product = cls.env["product.product"].create(
            {"name": "Lead test", "type": "service", "invoice_policy": "order", "list_price": 1_000_000}
        )
        cls.released = cls.env["mail.message.subtype"]._event(EVENT_RESULT_RELEASED)

    def setUp(self):
        super().setUp()
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, False)

    def new_order(self, contact):
        """The confirmed portal order of the lead request with the contact, nothing paid."""
        return self.env[MODEL_SALE_ORDER].create(
            {
                "partner_id": contact.id,
                "customer_id": self.customer.partner_id.id,
                "source": "portal",
                "state": "sale",
                "order_status": "confirmed",
                "test_request_id": self.request.id,
                "order_line": [(0, 0, {"product_id": self.product.id, "price_unit": 1_000_000, "tax_ids": False})],
            }
        )

    def issue(self):
        self.complete()
        self.sign()
        return self.report()

    def deliver(self, report):
        """Sales start the delivery the way the request says, and the courier records one not sent by e-mail; return
        the salesperson."""
        sales = start_as_sales(self, report)
        if report.sudo().status == "issued":
            self.as_person(report, self.courier).action_record_delivery("Mai Thi Lan")
        return sales

    def delivery_messages(self, report):
        return self.env["mail.message"].search(
            [
                ("model", "=", report._name),
                ("res_id", "=", report.id),
                ("subtype_id", "=", self.env.ref(DELIVERED_EVENT).id),
            ]
        )

    def save(self, **fields):
        """Save the notification preferences page as Phạm Thị Hoa with the boxes and contacts given."""
        self.authenticate("hoa.wf06", "hoa.wf06")
        page = self.url_open("/my/notifications")
        found = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        self.assertIsNotNone(found)
        token = found.group(1) if found else ""
        return self.url_open("/my/notifications", data={"csrf_token": token, **fields})

    def earlier_notice(self, partner):
        """A Results released notice of the order sent before the preferences change."""
        return self.env["mail.message"].raise_event(
            EVENT_RESULT_RELEASED, self.order, f"order:{self.order.id}:earlier", "Earlier results.", partners=partner
        )

    def released_notice(self, report):
        return self.env["mail.message"].search([("notification_key", "=", f"test_report:{report.id}:issued")])

    @staticmethod
    def channels(message):
        """Each contact the message reached, with whether it was e-mailed and shown in the portal."""
        return {
            notification.res_partner_id: (bool(notification.mail_mail_id), notification.portal_visible)
            for notification in message.notification_ids
        }

    def test_an_unpaid_order_on_credit_has_its_report_delivered_by_email(self):
        self.order = self.new_order(self.hoa)
        self.order.on_credit = True
        self.request.write({"delivery_method": "email", "report_recipient_id": self.hoa.id})
        report = self.issue()
        self.assertNotEqual(self.order.payment_status, "paid")

        sales = self.deliver(report)

        self.assertTrue(report.delivered_at)
        self.assertEqual(report.delivered_by_id, sales)
        self.assertNotIn(report, self.waiting_for("to_deliver"))
        message = self.delivery_messages(report)
        self.assertEqual(html2plaintext(message.body), f"Test report {report.code} is attached.")
        self.assertEqual(message.attachment_ids, report.attachment_id)
        self.assertEqual(message.notification_ids.res_partner_id, self.hoa)
        self.assertEqual(message.notification_ids.mail_mail_id.email_to, self.hoa.email)

    def test_the_orders_result_reads_issued_then_sent_once_its_delivery_is_recorded(self):
        self.order = self.new_order(self.hoa)
        self.order.on_credit = True
        self.request.write({"delivery_method": "in_person"})
        report = self.issue()
        self.assertEqual(
            (self.order.order_status, self.order.customer_status, self.order.result_status),
            ("completed", "completed", "reported"),
        )

        self.deliver(report)

        self.order.invalidate_recordset(["result_status", "customer_status"])
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertEqual(
            (self.order.order_status, self.order.customer_status, self.order.result_status),
            ("completed", "completed", "delivered"),
        )
        labels = dict(self.order._fields["result_status"]._description_selection(self.env))
        self.assertEqual((labels["reported"], labels["delivered"]), ("Issued", "Sent"))

    def test_the_report_of_an_unpaid_order_not_on_credit_is_not_delivered_by_post(self):
        self.order = self.new_order(self.hoa)
        self.request.write({"delivery_method": "post", "delivery_note": "12 Nguyen Hue"})
        report = self.issue()

        with self.assertRaises(UserError) as refused:
            self.deliver(report)

        self.assertEqual(
            refused.exception.args[0], f"{report.code} is sent once order {self.order.name} is paid in full."
        )
        report.invalidate_recordset()
        self.assertEqual(
            (report.status, report.delivered_at, report.delivered_by_id), ("issued", False, self.courier.browse())
        )
        self.assertFalse(self.delivery_messages(report))

    def test_saving_email_only_for_results_released_sends_the_next_notice_by_email_only(self):
        self.order = self.new_order(self.hoa)
        preferences = self.env[MODEL_NOTIFICATION_PREFERENCE].with_user(self.hoa_user)
        preferences.set_own(self.released, CHANNEL_EMAIL, False)
        preferences.set_own(self.released, CHANNEL_POPUP, True)
        earlier = self.earlier_notice(self.hoa)
        self.assertEqual(self.channels(earlier), {self.hoa: (False, True)})

        response = self.save(**{"result.released:email": "on"})

        self.assertIn(SAVED, response.text)
        report = self.issue()
        self.assertEqual(self.channels(self.released_notice(report)), {self.hoa: (True, False)})
        self.assertEqual(self.channels(earlier), {self.hoa: (False, True)})

    def test_saving_both_channels_and_a_contact_sends_the_next_notice_to_that_contact_both_ways(self):
        self.order = self.new_order(self.khoa)
        earlier = self.earlier_notice(self.khoa)
        self.assertEqual(self.channels(earlier), {self.khoa: (True, False)})

        response = self.save(
            **{
                "result.released:email": "on",
                "result.released:popup": "on",
                "contact:result.released": str(self.hoa.id),
            }
        )

        self.assertIn(SAVED, response.text)
        route = self.env[MODEL_NOTIFICATION_CONTACT].search([("event_id", "=", self.released.id)])
        self.assertEqual((route.partner_id, route.contact_id), (self.customer.partner_id, self.hoa))
        report = self.issue()
        notice = self.released_notice(report)
        self.assertEqual(self.channels(notice), {self.hoa: (True, True)})
        self.assertEqual(notice.notification_ids.mail_mail_id.email_to, self.hoa.email)
        self.assertEqual(self.channels(earlier), {self.khoa: (True, False)})

    def test_saving_results_released_with_both_channels_off_is_saved_for_future_notices(self):
        self.order = self.new_order(self.hoa)
        earlier = self.earlier_notice(self.hoa)
        self.assertEqual(self.channels(earlier), {self.hoa: (True, True)})

        response = self.save()

        self.assertIn(SAVED, response.text)
        saved = self.env[MODEL_NOTIFICATION_PREFERENCE].search(
            [("user_id", "=", self.hoa_user.id), ("event_id", "=", self.released.id)]
        )
        self.assertEqual(
            {(row.channel, row.enabled) for row in saved}, {(CHANNEL_EMAIL, False), (CHANNEL_POPUP, False)}
        )
        self.assertEqual(self.channels(earlier), {self.hoa: (True, True)})
