from odoo.tests import tagged

from .order_case import OrderCase


@tagged("post_install", "-at_install")
class TestNoticeEmail(OrderCase):
    """What the email of a sent quotation tells the customer and whom it lets them answer."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sales.partner_id.write({"email": "thu@medilab.example", "phone": "0909 111 222"})
        cls.contact.lang = "en_US"

    def quotation_email(self, order):
        return self.env["mail.mail"].search(
            [
                ("email_to", "=", self.contact.email),
                ("mail_message_id.model", "=", "sale.order"),
                ("mail_message_id.res_id", "=", order.id),
            ],
            order="id desc",
            limit=1,
        )

    def test_a_sent_quotation_asks_the_portal_customer_to_pay_on_the_order_page(self):
        order = self.sent_order()
        quotation = order.sudo().quotation_ids[:1]

        mail = self.quotation_email(order)

        sent = mail._prepare_outgoing_list()[0]
        self.assertTrue(sent["subject"].endswith(f" – {quotation.code}"))
        self.assertIn(">Pay<", str(mail.body_html or ""))
        self.assertIn(f"{order.get_base_url()}/orders/{order.id}", str(mail.body_html or ""))
        self.assertIn("Dear Pham Thi Hoa,", str(mail.body_html or ""))
        for text in ("Order number", order.name, "Total", order.currency_id.format(order.amount_total)):
            self.assertIn(text, str(mail.body_html or ""))
        self.assertIn("Payment deadline", str(mail.body_html or ""))
        self.assertIn("Nguyen Thi Thu", str(mail.body_html or ""))
        self.assertEqual(sent["reply_to"], self.sales.email_formatted)
        self.assertTrue(mail.attachment_ids)

    def test_a_customer_without_a_portal_account_is_told_whom_to_ask_instead_of_a_button(self):
        self.portal.active = False
        order = self.sent_order()

        mail = self.quotation_email(order)

        self.assertNotIn(">Pay<", str(mail.body_html or ""))
        self.assertIn("If you have any questions, contact Nguyen Thi Thu: 0909 111 222", str(mail.body_html or ""))
