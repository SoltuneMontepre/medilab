from datetime import datetime

from odoo.tests import Form, tagged
from odoo.tools import html2plaintext

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_SEND
from odoo.addons.sol_commerce.constants.notifications import EVENT_QUOTATION_SENT
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestQuotationLanguage(OrderCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("vi_VN")

    def send(self, customer_lang, user, order=None):
        """Send the quotation as the user does, in the user's interface language."""
        self.contact.lang = customer_lang
        order = order or self.make_quotable_order()
        order.with_user(user).with_context(lang=user.lang).action_send_quotation()
        return order

    def notice(self, order):
        return order.message_ids.filtered(lambda message: message.subtype_id.code == EVENT_QUOTATION_SENT)

    def test_the_customer_reads_the_quotation_notice_in_their_language(self):
        self.sales.lang = "en_US"
        order = self.send("vi_VN", self.sales)

        notice = self.notice(order)
        self.assertIn("đã sẵn sàng", (notice.body or ""))
        self.assertNotIn("is ready", assert_instance(notice.body, str))

    def test_an_english_customer_reads_it_in_english_when_sales_works_in_vietnamese(self):
        self.sales.lang = "vi_VN"
        order = self.send("en_US", self.sales)

        self.assertIn("is ready", (self.notice(order).body or ""))

    def test_the_dialog_writes_money_and_the_deadline_as_the_customer_language_does(self):
        self.sales.lang = "vi_VN"
        self.contact.lang = "en_US"
        order = self.make_quotable_order()
        action = order.with_user(self.sales).with_context(medilab_quotation_dialog=True).action_send_quotation()
        form = Form(
            self.env[MODEL_QUOTATION_SEND].with_user(self.sales).with_context(**action["context"], lang="vi_VN")
        )
        deadline = datetime(2030, 1, 2, 11, 18, 18)
        form.payment_deadline = deadline
        form.save().action_send()

        body = html2plaintext(self.notice(order).body or "")
        # The deadline is written in the customer's language and time zone, whoever sends the quotation.
        customer = self.env["mail.message"]._recipient_env(self.contact)
        self.assertIn(f"{int(order.amount_total):,}", body)
        self.assertIn(f"before {notice_datetime(customer, deadline)}.", body)

    def test_the_notice_without_an_advance_follows_the_customer_language(self):
        self.allow_credit()
        order = self.make_quotable_order()
        order.advance_method = "none"
        self.head.lang = "en_US"
        self.send("vi_VN", self.head, order)

        self.assertIn("Hãy chấp nhận trước", (self.notice(order).body or ""))

    def test_sending_a_payment_request_does_not_generate_an_invoice_note(self):
        self.sales.lang = "vi_VN"
        order = self.send("en_US", self.sales)

        bodies = (order.message_ids - self.notice(order)).mapped("body")
        self.assertFalse(any("Hoá đơn khoản trả trước" in (body or "") for body in bodies), bodies)
        self.assertFalse(order.invoice_ids)
        self.assertIn("is ready", (self.notice(order).body or ""))
