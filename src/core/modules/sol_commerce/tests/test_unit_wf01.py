import os
import re
from datetime import datetime, timedelta
from unittest.mock import patch
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from lxml import etree

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged
from odoo.tools import html2plaintext
from odoo.tools.safe_eval import safe_eval

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import (
    MODEL_QUOTATION,
    MODEL_QUOTATION_SEND,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_commerce.constants.notifications import (
    EVENT_BALANCE_REQUESTED,
    EVENT_ORDER_UPDATED,
    EVENT_QUOTATION_SENT,
)
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER
from odoo.addons.sol_commerce.constants.xml_ids import PUBLIC_PARTNER
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.constants.notifications import VIETNAM_ZONE
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.english_visitor import EnglishVisitor

PASSWORD = "portal-unit-wf01-pass-1"
QUOTATION_TASK_TYPE = "sol_commerce.task_type_order_quotation"
UNCLAIMED_QUEUE = "sol_commerce.action_medilab_sale_order_queue"
PAYOS_PROVIDER = "sol_commerce.payment_provider_payos"
PAYOS_METHOD = "sol_commerce.payment_method_payos_qr"
LEAD_PRICE = 280_000
LEAD_TOTAL = 308_000
ADVANCE_STILL_NEEDED = 92_400


@tagged("post_install", "-at_install")
class TestUnitWf01(EnglishVisitor, OrderCase):
    """WF-01 unit cases: Lead (Pb) costs 280,000 VND with 10% VAT, 308,000 VND in all; the quotation task goes to the
    Sales role."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lead_price.list_price = LEAD_PRICE
        cls.env.ref(QUOTATION_TASK_TYPE).role_id = cls.sales_person.role_ids

    def setUp(self):
        super().setUp()
        self.portal.password = PASSWORD

    def csrf_token(self, path):
        match = re.search(r'name="csrf_token" value="([^"]+)"', self.url_open(path).text)
        if match is None:
            self.fail(f"{path} has no CSRF token.")
        return match.group(1)

    def post(self, path, page, **data):
        response = self.url_open(path, data={"csrf_token": self.csrf_token(page), **data}, allow_redirects=False)
        self.env.invalidate_all()
        return response

    def refused_with(self, response, message):
        """The answer sends the customer back with the message, which the page it leads to shows."""
        self.assertEqual(response.status_code, 303)
        location = response.headers["Location"]
        self.assertNotIn(message, unquote(location))
        self.assertIn(message, self.url_open(location).text)

    def plain(self, html):
        return " ".join(html2plaintext(html or "").split())

    def notices(self, record, event, partner):
        return (
            self.env["mail.message"]
            .sudo()
            .search([("model", "=", record._name), ("res_id", "=", record.id)])
            .filtered(
                lambda message: message.subtype_id.code == event and partner in message.notification_ids.res_partner_id
            )
        )

    def unclaimed_queue(self, user):
        domain = safe_eval(self.env.ref(UNCLAIMED_QUEUE).domain)
        return self.env[MODEL_SALE_ORDER].with_user(user).search(domain)

    def quotation_task(self, order):
        return self.env[MODEL_TASK].search([("document_model", "=", order._name), ("document_id", "=", order.id)])

    def header_button_shown(self, order, user, name):
        """Whether the order's form shows the header button to the user, by its invisible expression."""
        arch = etree.fromstring(self.env[MODEL_SALE_ORDER].with_user(user).get_view(view_type="form")["arch"])
        buttons = arch.xpath(f"//header/button[@name='{name}']")
        if not isinstance(buttons, list) or not buttons:
            return False
        button = buttons[0]
        if not isinstance(button, etree._Element):
            self.fail(f"{name} is not a button.")
        expression = button.get("invisible")
        if not expression:
            return True
        record = order.with_user(user)
        values = {}
        for field_name in set(re.findall(r"\b[a-z_]+\b", expression)) & set(record._fields):
            value = record[field_name]
            field = record._fields[field_name]
            if field.type == "many2one":
                value = value.id or False
            elif field.type in ("one2many", "many2many"):
                value = value.ids
            values[field_name] = value
        return not safe_eval(expression, values)

    def submitted_portal_order(self, customer):
        return self.env[MODEL_SALE_ORDER].search(
            [("customer_id", "=", customer.id), ("order_status", "=", "submitted")], order="id desc", limit=1
        )

    def visitor_cart(self):
        return self.env[MODEL_SALE_ORDER].search(
            [("partner_id", "=", self.env.ref(PUBLIC_PARTNER).id), ("order_status", "=", "draft")],
            order="id desc",
            limit=1,
        )

    def assert_submitted(self, response, order, contact):
        self.assertEqual(response.status_code, 200)
        self.assertIn("Order submitted", response.text)
        self.assertIn(order.name, response.text)
        self.assertEqual(order.order_status, "submitted")
        self.assertFalse(order.user_id)
        self.assertIn(order, self.unclaimed_queue(self.sales))
        notice = self.notices(order, EVENT_ORDER_UPDATED, contact).filtered(
            lambda message: message.notification_key == f"order:{order.id}:submitted"
        )
        self.assertEqual(len(notice), 1)
        self.assertEqual(notice.subject, "Order was submitted")

    def test_a_signed_in_customer_submits_a_parameter_for_pickup_and_sees_the_order_submitted(self):
        self.authenticate(self.portal.login, PASSWORD)
        self.post("/catalog/add", "/catalog", product_tmpl_id=self.lead_product.id)

        response = self.post(
            "/cart/submit", "/cart/details", collection_method="pickup", collection_address="12 Nguyen Hue, Quan 1"
        )

        order = self.submitted_portal_order(self.customer)
        self.assertEqual(order._catalog_lines().product_id.product_tmpl_id, self.lead_product)
        self.assertEqual((order.collection_method, order.collection_address), ("pickup", "12 Nguyen Hue, Quan 1"))
        self.assert_submitted(response, order, self.contact)

    def test_a_signed_in_customer_submits_a_package_for_drop_off_and_sees_the_order_submitted(self):
        self.authenticate(self.portal.login, PASSWORD)
        self.post("/catalog/add", "/catalog", product_tmpl_id=self.package_product.id)

        response = self.post("/cart/submit", "/cart/details", collection_method="drop_off")

        order = self.submitted_portal_order(self.customer)
        self.assertEqual(order._catalog_lines().product_id.product_tmpl_id, self.package_product)
        self.assertEqual(order.collection_method, "drop_off")
        self.assert_submitted(response, order, self.contact)

    def test_a_visitor_submits_with_a_name_and_an_email_and_becomes_the_order_contact(self):
        self.post("/catalog/add", "/catalog", product_tmpl_id=self.lead_product.id)
        order = self.visitor_cart()

        response = self.post(
            "/cart/submit",
            "/cart/details",
            name="Tran Thi Lan",
            email="lan@example.com",
            phone="0901 000 111",
            collection_method="pickup",
            collection_address="25 Le Loi, Quan 1",
        )

        contact = order.partner_id
        self.assertEqual((contact.name, contact.email), ("Tran Thi Lan", "lan@example.com"))
        self.assertEqual(order.customer_id, contact)
        self.assertEqual((order.collection_method, order.collection_address), ("pickup", "25 Le Loi, Quan 1"))
        self.assert_submitted(response, order, contact)

    def assert_visitor_refused(self, message, **details):
        self.post("/catalog/add", "/catalog", product_tmpl_id=self.lead_product.id)
        order = self.visitor_cart()
        partners = self.env["res.partner"].search_count([])

        response = self.post("/cart/submit", "/cart/details", collection_method="drop_off", **details)

        self.refused_with(response, message)
        self.assertEqual(order.order_status, "draft")
        self.assertEqual(order.partner_id, self.env.ref(PUBLIC_PARTNER))
        self.assertEqual(self.env["res.partner"].search_count([]), partners)

    def test_a_visitor_with_an_email_of_spaces_only_is_asked_for_an_email(self):
        self.assert_visitor_refused("Enter an e-mail address.", name="Le Van Khach", email="   ")

    def test_a_visitor_with_an_invalid_email_is_asked_for_a_valid_one(self):
        self.assert_visitor_refused("Enter a valid e-mail address.", name="Le Van Khach", email="not-an-email")

    def test_a_cart_quantity_that_is_not_a_whole_number_is_refused(self):
        refused = self.post("/catalog/add", "/catalog", product_tmpl_id=self.lead_product.id, quantity="1.5")
        self.refused_with(refused, "A catalog line needs a whole number of tests.")
        self.assertFalse(self.visitor_cart().order_line)

        self.post("/catalog/add", "/catalog", product_tmpl_id=self.lead_product.id)
        line = self.visitor_cart()._catalog_lines()
        refused = self.post("/cart/line", "/cart", line_id=line.id, quantity="2.5")
        self.refused_with(refused, "A catalog line needs a whole number of tests.")
        self.assertEqual(line.product_uom_qty, 1)

    def test_a_visitor_without_a_name_is_asked_for_their_name(self):
        self.assert_visitor_refused("Enter your name.", name="", email="khach@example.com")

    def test_a_visitor_without_a_name_or_an_email_is_asked_for_the_email_first(self):
        self.assert_visitor_refused("Enter an e-mail address.", name="", email="")

    def assert_claimed_by(self, user, person):
        order = self.make_order([(self.lead_product, 1)], advance_method="cash", advance_mode="full")
        order.action_submit()
        task = self.quotation_task(order)
        self.assertIn(order, self.unclaimed_queue(user))

        action = assert_instance(order.with_user(user).action_claim(), dict)

        self.assertEqual((order.order_status, order.user_id), ("claimed", user))
        self.assertEqual(
            (action["res_model"], action["res_id"], action["views"]), (MODEL_SALE_ORDER, order.id, [[False, "form"]])
        )
        self.assertNotIn(order, self.unclaimed_queue(user))
        self.assertNotIn(order, self.unclaimed_queue(self.head))
        notice = self.notices(order, EVENT_ORDER_UPDATED, self.contact).filtered(
            lambda message: message.notification_key == f"order:{order.id}:claimed"
        )
        self.assertEqual(len(notice), 1)
        self.assertEqual(notice.subject, "Order was claimed")
        self.assertEqual((task.assignee_id, task.status), (person, "assigned"))
        self.assertIn(task, self.env[MODEL_TASK].with_user(user).search([("is_mine", "=", True)]))

    def test_a_salesperson_claims_a_submitted_order(self):
        self.assert_claimed_by(self.sales, self.sales_person)

    def test_a_second_salesperson_claims_a_submitted_order(self):
        self.assert_claimed_by(self.other_sales, self.other_person)

    def test_the_head_of_sales_claims_a_submitted_order(self):
        self.assert_claimed_by(self.head, self.head_person)

    def send_dialog(self, order, user):
        action = order.with_user(user).with_context(medilab_quotation_dialog=True).action_send_quotation()
        self.assertEqual(action["res_model"], MODEL_QUOTATION_SEND)
        return Form(self.env[MODEL_QUOTATION_SEND].with_user(user).with_context(**action["context"]))

    def assert_sent_with_default_deadline(self, order, form, user):
        before = fields.Datetime.now()
        deadline = form.payment_deadline
        if not isinstance(deadline, datetime):
            self.fail("The dialog gives no payment deadline.")
        self.assertAlmostEqual(deadline, before + timedelta(days=3), delta=timedelta(minutes=5))

        form.save().action_send()

        self.assertEqual(order.amount_total, LEAD_TOTAL)
        quotation = order._latest_quotation()
        self.assertEqual((quotation.revision, quotation.status), (1, "sent"))
        self.assertEqual(quotation.attachment_id.mimetype, "application/pdf")
        self.assertTrue(quotation.attachment_id.raw)
        self.assertEqual(order.quotation_follow_up, "unpaid")
        self.assertEqual(dict(order._fields["quotation_follow_up"].selection)["unpaid"], "Unpaid")
        self.assertFalse(order.sudo().invoice_ids)
        notice = self.notices(order, EVENT_QUOTATION_SENT, self.contact)
        self.assertEqual(len(notice), 1)
        self.assertEqual(notice.attachment_ids, quotation.attachment_id)
        reader = self.env["mail.message"]._recipient_env(self.contact)
        return quotation, notice, notice_datetime(reader, order.payment_deadline)

    def test_sales_sends_a_full_percentage_advance_with_its_pdf_and_one_open_request(self):
        order = self.make_quotable_order()
        form = self.send_dialog(order, self.sales)
        form.payment_method = "online"
        form.advance_mode = "percentage"
        form.advance_value = 100

        quotation, notice, deadline = self.assert_sent_with_default_deadline(order, form, self.sales)

        requests = order.sudo().payment_request_ids
        self.assertEqual(len(requests), 1)
        self.assertEqual((requests.kind, requests.state, requests.amount), ("advance", "open", LEAD_TOTAL))
        self.assertEqual(requests.quotation_id, quotation)
        amount = order.currency_id.format(LEAD_TOTAL)
        self.assertIn(
            self.plain(notice.body),
            [
                f"Quotation {code} is ready. Pay the advance of {' '.join(amount.split())} before {deadline}."
                for code in (quotation.code, order.name)
            ],
        )

    def test_the_head_of_sales_sends_without_an_advance_and_no_payment_request(self):
        self.allow_credit()
        order = self.make_quotable_order()
        form = self.send_dialog(order, self.head)
        form.advance_mode = "none"

        quotation, notice, deadline = self.assert_sent_with_default_deadline(order, form, self.head)

        self.assertFalse(order.sudo().payment_request_ids)
        self.assertFalse(order.payment_request_id)
        self.assertFalse(quotation.payment_request_ids)
        self.assertIn(
            self.plain(notice.body),
            [f"Quotation {code} is ready. Accept it before {deadline}." for code in (quotation.code, order.name)],
        )

    def test_sales_sends_a_quotation_discounted_below_the_approval_threshold_without_approval(self):
        self.env["ir.config_parameter"].set_float(APPROVAL_DISCOUNT_PARAMETER, 20)
        order = self.make_quotable_order()
        order._catalog_lines().discount = 10

        self.assertFalse(order.quotation_approval)
        order.with_user(self.sales).action_send_quotation()

        self.assertEqual((order.state, order.approval_status), ("sent", "none"))

    def advance_order(self, method):
        """A portal order sent with a 30% advance of its 308,000 VND, of which 92,400 VND are still needed."""
        order = self.make_quotable_order()
        order.write({"payment_method": method, "advance_mode": "percentage", "advance_value": 30})
        order.with_user(self.sales).action_send_quotation()
        request = order.sudo().payment_request_id
        self.assertEqual(request.remaining_amount, ADVANCE_STILL_NEEDED)
        return order, request

    def pay_on_portal(self, order, request, **data):
        self.authenticate(self.portal.login, PASSWORD)
        return self.post(
            f"/orders/{order.id}/payment-requests/{request.id}/pay", f"/orders/{order.id}/quotation", **data
        )

    def turn_payos_on(self):
        self.env.ref(PAYOS_PROVIDER).is_published = True
        self.env.ref(PAYOS_METHOD).active = True

    def payos_transactions(self, request):
        return self.env["payment.transaction"].sudo().search([("payment_request_id", "=", request.id)])

    def test_paying_the_advance_with_payos_opens_the_payos_page_for_all_that_is_still_needed(self):
        self.turn_payos_on()
        order, request = self.advance_order("online")
        environment = {key: value for key, value in os.environ.items() if not key.startswith("PAYOS_")}

        with patch.dict(os.environ, environment, clear=True), patch("requests.request") as payos:
            response = self.pay_on_portal(order, request, method="payos", amount="46200")

        payos.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertIn("PayOS is preparing the payment link.", response.text)
        self.assertEqual(self.payos_transactions(request).mapped("amount"), [ADVANCE_STILL_NEEDED])

    def test_payos_refuses_an_expired_advance_request(self):
        self.turn_payos_on()
        order, request = self.advance_order("online")
        order.payment_deadline = fields.Datetime.now() - timedelta(hours=1)
        self.env[MODEL_QUOTATION]._flag_expired()
        self.assertEqual(request.state, "expired")

        response = self.pay_on_portal(order, request, method="payos")

        self.refused_with(response, "This payment request no longer takes new payments.")
        self.assertFalse(self.payos_transactions(request))

    def vietnam_time(self, offset):
        return (datetime.now(ZoneInfo(VIETNAM_ZONE)) + offset).strftime("%Y-%m-%dT%H:%M")

    def reported_transfers(self, request):
        return self.env["account.payment"].sudo().search([("payment_request_id", "=", request.id)])

    def test_a_reported_transfer_received_in_the_future_is_refused(self):
        order, request = self.advance_order("bank_transfer")

        response = self.pay_on_portal(
            order,
            request,
            method="bank_transfer",
            received_at=self.vietnam_time(timedelta(days=1)),
            reference="FT26112902",
        )

        self.refused_with(response, "The receipt time cannot be in the future.")
        self.assertFalse(self.reported_transfers(request))

    def assert_confirmed_with_expected_samples(self, order, samples):
        self.assertEqual(order.order_status, "confirmed")
        request = order.test_request_id
        self.assertEqual(request.status, "confirmed")
        self.assertEqual(request.customer_id, self.customer_record)
        self.assertEqual(len(request.sample_ids), len(samples))
        self.assertEqual(request.sample_ids.mapped("customer_sample_name"), samples.mapped("customer_sample_name"))
        self.assertEqual(request.sample_ids.test_ids.parameter_id, self.parameter)

    def assert_balance_requested(self, order, verified):
        balance = order.sudo().payment_request_id
        remaining = LEAD_TOTAL - verified
        self.assertEqual((balance.kind, balance.state, balance.amount), ("balance", "open", remaining))
        notice = self.notices(order, EVENT_BALANCE_REQUESTED, self.contact)
        self.assertEqual(len(notice), 1)
        amount = " ".join(order.currency_id.format(remaining).split())
        self.assertTrue(
            self.plain(notice.body).startswith(f"Pay the remaining {amount} for order {order.name}"),
            self.plain(notice.body),
        )

    def test_sales_confirms_a_portal_order_whose_advance_is_verified_in_full(self):
        order = self.make_quotable_order()
        order.write({"payment_method": "bank_transfer", "advance_mode": "percentage", "advance_value": 30})
        samples = order.sample_ids
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        self.assertEqual(order.quotation_follow_up, "paid")

        order.with_user(self.sales).action_confirm_order()

        self.assert_confirmed_with_expected_samples(order, samples)
        self.assert_balance_requested(order, ADVANCE_STILL_NEEDED)
        self.assertTrue(self.header_button_shown(order, self.sales, "action_start_sample_collection"))

    def test_the_head_of_sales_confirms_a_credit_customer_s_sales_order_sent_without_an_advance(self):
        self.allow_credit()
        order = self.make_quotable_order()
        order.write({"source": "sales", "advance_method": "none", "user_id": self.head.id})
        samples = order.sample_ids
        order.with_user(self.head).action_send_quotation()
        self.assertEqual(order.quotation_follow_up, "unpaid")
        self.assertTrue(self.header_button_shown(order, self.head, "action_confirm_order"))

        order.with_user(self.head).action_confirm_order()

        self.assert_confirmed_with_expected_samples(order, samples)
        self.assertTrue(order.on_credit)
        self.assertEqual(order.payment_badge_status, "on_credit")
        self.assertFalse(order.payment_request_id)
        self.assertFalse(order.sudo().payment_request_ids)
        self.assertTrue(self.header_button_shown(order, self.head, "action_start_sample_collection"))

    def test_confirm_order_is_not_offered_while_a_new_revision_is_unsent(self):
        order = self.sent_order()
        self.pay_advance(order)
        order.with_user(self.sales).action_revise_quotation()
        self.assertEqual(order.state, "draft")

        self.assertFalse(self.header_button_shown(order, self.sales, "action_confirm_order"))
        with self.assertRaisesRegex(UserError, "The quotation is being revised. Send the new revision first."):
            order.with_user(self.sales).action_confirm_order()
        self.assertEqual(order.order_status, "claimed")
        self.assertFalse(order.test_request_id)

    def test_sales_confirms_a_portal_order_the_customer_accepted_without_an_advance(self):
        self.allow_credit()
        order = self.make_quotable_order()
        order.write({"advance_method": "none", "user_id": self.head.id})
        samples = order.sample_ids
        order.with_user(self.head).action_send_quotation()
        order._latest_quotation().with_user(self.portal).sudo().action_accept()
        self.assertEqual(order.quotation_follow_up, "accepted")

        order.with_user(self.head).action_confirm_order()

        self.assert_confirmed_with_expected_samples(order, samples)
        self.assertTrue(order.on_credit)
        self.assertFalse(order.sudo().payment_request_ids)
