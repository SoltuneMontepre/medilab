import re

from lxml import html

from odoo.tests import HttpCase, tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.audit_case import AuditLookup

PASSWORD = "portal-quotation-pass-1"


@tagged("post_install", "-at_install")
class TestQuotationPortal(AuditLookup, HttpCase, OrderCase):
    """The customer of an order opens its quotation, sees the revisions and declines with a reason."""

    def setUp(self):
        super().setUp()
        self.portal.password = PASSWORD
        self.order = self.make_quotable_order()
        self.order.with_user(self.sales).action_send_quotation()
        self.quotation = self.order._latest_quotation()
        self.authenticate(self.portal.login, PASSWORD)

    def page(self):
        return self.url_open(f"/orders/{self.order.id}/quotation")

    def csrf_token(self):
        match = re.search(r'name="csrf_token" value="([^"]+)"', self.page().text)
        if match is None:
            self.fail("The quotation page has no CSRF token.")
        return match.group(1)

    def post_decline(self, reason):
        return self.url_open(
            f"/orders/{self.order.id}/quotation/decline",
            data={"csrf_token": self.csrf_token(), "reason": reason},
            allow_redirects=False,
        )

    def test_declining_asks_for_confirmation_in_the_customers_language(self):
        self.env["res.lang"]._activate_lang("vi_VN")
        self.env["ir.module.module"]._load_module_terms(["sol_commerce"], ["vi_VN"], overwrite=True)
        self.portal.lang = "vi_VN"

        response = self.url_open(f"/vi/orders/{self.order.id}/quotation")
        page = assert_instance(html.fromstring(response.text), html.HtmlElement)

        dialog = page.xpath("//*[@id='quotation_decline_dialog']")
        self.assertEqual(len(dialog), 1)
        self.assertIn(self.quotation.code, dialog[0].text_content())
        self.assertIn("Nhân viên kinh doanh sẽ được thông báo và đơn hàng vẫn mở.", dialog[0].text_content())
        self.assertIn("Yêu cầu thanh toán tạm ứng sẽ được thay thế.", dialog[0].text_content())
        self.assertEqual(page.xpath("//textarea[@id='quotation_decline_reason']/@title"), ["Nhập lý do."])

    def test_customer_opens_the_quotation(self):
        response = self.page()

        self.assertEqual(response.status_code, 200)
        self.assertIn(self.quotation.code, response.text)
        self.assertIn(self.lead_product.name, response.text)
        self.assertIn("Advance payment request", response.text)
        self.assertIn("Revisions", response.text)
        self.assertIn(f"/orders/{self.order.id}/quotation/{self.quotation.id}/pdf", response.text)
        self.assertNotIn("Earlier revisions were replaced", response.text)

    def test_the_quotation_shows_its_payment_request_and_rejects_a_second_pending_transfer(self):
        request = self.order.payment_request_id
        path = f"/orders/{self.order.id}/payment-requests/{request.id}/pay"
        response = self.page()
        self.assertIn(path, response.text)
        self.assertIn('id="payment_request_remaining"', response.text)
        self.assertNotIn("/my/invoices/", response.text)

        def report_transfer(amount, reference):
            return self.url_open(
                path,
                data={
                    "csrf_token": self.csrf_token(),
                    "amount": amount,
                    "method": "bank_transfer",
                    "reference": reference,
                },
                allow_redirects=False,
            )

        first = report_transfer(1000, "FT1212")
        self.assertEqual(first.status_code, 303)
        self.assertNotIn("error=", first.headers["Location"])
        confirmation = self.url_open(first.headers["Location"]).text
        self.assertIn("We are verifying your payment.", confirmation)
        self.assertIn('id="payment_request_pending"', confirmation)
        self.assertIn('id="payment_request_remaining"', confirmation)
        self.assertNotIn("Your payment has been submitted and is awaiting verification.", confirmation)
        self.assertNotIn("Collection method", confirmation)
        self.assertNotIn('name="method" value="bank_transfer"', confirmation)

        second = report_transfer(2000, "FT3434")
        self.assertEqual(second.status_code, 303)
        page = self.url_open(second.headers["Location"])
        self.assertIn("A bank transfer is already pending for this payment request.", page.text)
        self.assertEqual(len(request.payment_ids), 1)
        self.assertEqual(request.payment_ids.memo, "FT1212")
        self.assertEqual(request.pending_amount, request.amount)
        self.assertEqual(request.verified_amount, 0)
        self.assertEqual(request.remaining_amount, request.amount)

    def test_a_declined_quotation_offers_no_payment(self):
        self.post_decline("Too expensive")

        response = self.page()

        self.assertIn("Advance payment request", response.text)
        self.assertNotIn('name="method" value="bank_transfer"', response.text)
        # Its superseded request needs nothing more.
        self.assertEqual(self.order.payment_request_id.state, "superseded")
        self.assertNotIn("Still needed", response.text)

    def test_an_expired_request_needs_nothing_more(self):
        self.order.payment_request_id.sudo().state = "expired"

        self.assertNotIn("Still needed", self.page().text)

    def test_a_declined_revision_stays_declined_in_the_revisions(self):
        self.post_decline("Too expensive")
        self.order.with_user(self.sales).action_revise_quotation()
        self.order.with_user(self.sales).action_send_quotation()

        found = html.fromstring(self.page().text).xpath("//h2[.='Revisions']/following-sibling::div[1]//tbody/tr")
        if not isinstance(found, list):
            self.fail("The page lists no revisions.")
        rows = [
            (row.findtext("td[1]"), row.findtext("td[3]"))
            for row in (assert_instance(item, html.HtmlElement) for item in found)
        ]

        self.assertEqual(self.quotation.status, "replaced")
        self.assertEqual(rows, [("2", "Sent"), ("1", "Declined")])

    def test_a_revision_shows_the_replaced_banner_and_the_list(self):
        self.order.with_user(self.sales).action_revise_quotation()
        self.order.with_user(self.sales).action_send_quotation()
        second = self.order._latest_quotation()

        response = self.page()

        self.assertIn("Earlier revisions were replaced", response.text)
        self.assertIn(second.code, response.text)
        self.assertIn(self.quotation.code, response.text)
        self.assertIn(f"/orders/{self.order.id}/quotation/{self.quotation.id}/pdf", response.text)

    def test_customer_downloads_the_pdf(self):
        response = self.url_open(f"/orders/{self.order.id}/quotation/{self.quotation.id}/pdf")

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertTrue(response.content)
        entry = self.entries(self.quotation, "download")
        self.assertEqual(entry.user_id, self.portal)
        self.assertFalse(entry.change_ids)

    def test_customer_declines_with_a_reason(self):
        status = self.order.order_status

        response = self.post_decline("Too expensive")

        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.quotation.status, "declined")
        self.assertEqual(self.quotation.decline_reason, "Too expensive")
        self.assertEqual(self.order.order_status, status)
        messages = self.order.message_ids.filtered(lambda message: "Too expensive" in (message.body or ""))
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages.partner_ids, self.sales.partner_id)
        self.assertIn("Reason for declining", self.page().text)

    def send_without_an_advance(self):
        self.allow_credit()
        self.order = self.make_quotable_order()
        self.order.advance_method = "none"
        self.order.with_user(self.head).action_send_quotation()
        self.quotation = self.order._latest_quotation()

    def test_customer_accepts_a_quotation_sent_without_an_advance(self):
        self.send_without_an_advance()
        response = self.url_open(
            f"/orders/{self.order.id}/quotation/accept",
            data={"csrf_token": self.csrf_token()},
            allow_redirects=False,
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.quotation.status, "accepted")
        self.assertEqual(self.order.order_status, "claimed")
        self.assertFalse(self.order.test_request_id)
        self.assertNotIn("Accept the quotation before", self.page().text)

    def test_accept_is_offered_only_without_an_advance(self):
        self.assertNotIn("Accept quotation", self.page().text)
        self.send_without_an_advance()

        self.assertIn("Accept quotation", self.page().text)
        self.assertIn("Accept the quotation before", self.page().text)

    def test_accept_follows_the_payment_request_of_the_quotation(self):
        self.order.with_user(self.sales).action_revise_quotation()
        self.order.with_user(self.sales).write({"advance_method": "none"})

        self.assertNotIn("Accept quotation", self.page().text)

    def test_a_revision_in_progress_does_not_show_the_live_lines(self):
        total = self.quotation.amount_total
        self.assertIn(self.lead_product.name, self.page().text)
        self.order.with_user(self.sales).action_revise_quotation()
        self.order._catalog_lines().write({"price_unit": 1})

        text = self.page().text

        self.assertIn("This quotation is being revised", text)
        self.assertNotIn(self.lead_product.name, text)
        self.assertEqual(self.quotation.amount_total, total)

    def test_line_amounts_follow_the_discount(self):
        self.env["ir.config_parameter"].set_float(APPROVAL_DISCOUNT_PARAMETER, 0)
        self.order = self.make_quotable_order()
        self.order._catalog_lines().discount = 50
        self.order.with_user(self.sales).action_send_quotation()
        line = self.order._catalog_lines()

        self.assertLess(line.price_subtotal, line.price_unit * line.product_uom_qty)
        self.assertIn(f"{int(line.price_subtotal):,}", self.page().text)

    def test_declining_without_a_reason_redirects_with_an_error(self):
        response = self.post_decline("  ")

        self.assertEqual(response.status_code, 303)
        self.assertNotIn("error=", response.headers["Location"])
        self.assertIn("Give a reason for declining the quotation.", self.url_open(response.headers["Location"]).text)
        self.assertEqual(self.quotation.status, "sent")

    def test_another_customer_gets_a_404(self):
        other = self.env["res.partner"].create({"name": "Cong ty Khac", "is_company": True})
        user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Le Thi Khac",
                    "login": "portal.other",
                    "password": PASSWORD,
                    "partner_id": other.id,
                    "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
                }
            )
        )
        self.authenticate(user.login, PASSWORD)

        self.assertEqual(self.page().status_code, 404)
        self.assertEqual(self.url_open(f"/orders/{self.order.id}/quotation/{self.quotation.id}/pdf").status_code, 404)

    def test_quotation_actions_are_grouped_in_the_header(self):
        self.send_without_an_advance()

        tree = html.fromstring(self.page().text)
        actions = tree.xpath("//div[@id='quotation_actions']")
        if not isinstance(actions, list):
            self.fail("The quotation page has no grouped actions.")
        self.assertEqual(len(actions), 1)
        group = assert_instance(actions[0], html.HtmlElement)
        self.assertTrue(group.xpath(f".//form[@action='/orders/{self.order.id}/quotation/accept']"))
        self.assertTrue(group.xpath(f".//a[@href='/orders/{self.order.id}/quotation/{self.quotation.id}/pdf']"))
