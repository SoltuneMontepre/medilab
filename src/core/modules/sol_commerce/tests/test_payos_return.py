from odoo.tests import HttpCase, tagged

from .invoicing_case import InvoicingCase, post_legacy_advance_invoice


@tagged("post_install", "-at_install")
class TestPayosReturn(InvoicingCase, HttpCase):
    """The page PayOS sends the customer's browser back to."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("sol_commerce.payment_provider_payos").is_published = True
        cls.env.ref("sol_commerce.payment_method_payos_qr").active = True
        cls.invoice = post_legacy_advance_invoice(cls.order)
        cls.transaction = cls.env["payment.transaction"]._create_payos_transaction(cls.invoice)
        cls.transaction.with_context(payment_safe_write=True)._set_pending()
        cls.customer = cls.portal_user("payos.return.customer", cls.partner)

    def open_return(self, query):
        response = self.url_open(f"/payment/payos/return?{query}")
        self.assertEqual(response.status_code, 200)
        return response.text

    def pay(self, transaction, reference):
        self.env["payment.transaction"]._payos_apply_webhook(
            {
                "orderCode": int(transaction.reference),
                "amount": 1_000_000,
                "code": "00",
                "reference": reference,
                "transactionDateTime": "2026-10-12 10:00:00",
            }
        )

    def test_a_paid_query_does_not_confirm_the_payment(self):
        self.authenticate(self.customer.login, self.customer.login)

        page = self.open_return(f"code=00&cancel=false&status=PAID&orderCode={self.transaction.reference}")

        self.assertIn('id="wrapwrap"', page)
        self.assertIn('id="payos-confirming"', page)
        self.assertNotIn('id="payos-paid"', page)
        self.assertIn('http-equiv="refresh"', page)
        self.assertIn(f'href="/my/invoices/{self.invoice.id}"', page)
        self.assertEqual(self.transaction.state, "pending")
        self.assertFalse(self.transaction.payment_id)
        self.assertEqual(self.invoice.amount_residual, 5_000_000)

    def test_a_recorded_transfer_shows_as_received_with_the_way_back(self):
        self.pay(self.transaction, "FT-RETURN-PAID")
        self.authenticate(self.customer.login, self.customer.login)

        page = self.open_return(f"code=00&cancel=false&status=PAID&orderCode={self.transaction.reference}")

        self.assertIn('id="payos-paid"', page)
        self.assertNotIn('http-equiv="refresh"', page)
        self.assertIn(f'href="/my/invoices/{self.invoice.id}"', page)

    def test_a_cancelled_checkout_says_so_and_records_nothing(self):
        self.authenticate(self.customer.login, self.customer.login)

        page = self.open_return(f"code=00&cancel=true&status=CANCELLED&orderCode={self.transaction.reference}")

        self.assertIn('id="payos-cancelled"', page)
        self.assertNotIn('http-equiv="refresh"', page)
        self.assertEqual(self.transaction.state, "pending")

    def test_a_recorded_transfer_wins_over_a_cancelled_query(self):
        self.pay(self.transaction, "FT-RETURN-CANCEL")

        page = self.open_return(f"cancel=true&status=CANCELLED&orderCode={self.transaction.reference}")

        self.assertIn('id="payos-paid"', page)

    def test_a_visitor_who_cannot_open_the_invoice_sees_no_link_to_it(self):
        stranger = self.portal_user("payos.return.stranger", self.env["res.partner"].create({"name": "Tran Thi Binh"}))
        self.authenticate(stranger.login, stranger.login)

        page = self.open_return(f"orderCode={self.transaction.reference}")

        self.assertIn('id="payos-confirming"', page)
        self.assertNotIn("/my/invoices/", page)
        self.assertNotIn(self.partner.name, page)
        self.assertIn('href="/my"', page)

    def test_a_signed_out_visitor_sees_only_the_status(self):
        page = self.open_return(f"orderCode={self.transaction.reference}")

        self.assertIn('id="payos-confirming"', page)
        self.assertNotIn("/my/invoices/", page)

    def test_an_unknown_order_code_finds_no_payment(self):
        for query in ("orderCode=999999999", "orderCode=abc", ""):
            with self.subTest(query=query):
                self.assertIn('id="payos-unknown"', self.open_return(query))

    def test_a_payment_request_link_goes_back_to_its_quotation(self):
        attachment = self.env["ir.attachment"].create({"name": "Quotation", "type": "binary"})
        quotation = self.env["medilab.quotation"].create(
            {"order_id": self.order.id, "amount_total": 5_000_000, "attachment_id": attachment.id}
        )
        request = self.env["medilab.payment.request"].create(
            {"order_id": self.order.id, "quotation_id": quotation.id, "kind": "advance", "amount": 2_000_000}
        )
        self.order.payment_request_id = request
        link = self.env["payment.transaction"]._create_payos_transaction(request, 2_000_000)
        self.authenticate(self.customer.login, self.customer.login)

        page = self.open_return(f"orderCode={link.reference}")

        self.assertIn('id="payos-confirming"', page)
        self.assertIn(f'href="/orders/{self.order.id}/quotation"', page)
