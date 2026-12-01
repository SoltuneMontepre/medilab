from odoo.fields import Command
from odoo.tests import tagged

from .invoicing_case import InvoicingCase


@tagged("post_install", "-at_install")
class TestInvoiceAdjustmentCurrency(InvoicingCase):
    """An invoice in a currency other than the company's, as on a company that kept its chart."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.usd = cls.env.ref("base.USD")
        cls.usd.active = True
        cls.env["res.currency.rate"].create({"currency_id": cls.usd.id, "name": "2020-01-01", "rate": 1 / 26_000})
        cls.invoice = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "invoice_kind": "final",
                "partner_id": cls.partner.id,
                "currency_id": cls.usd.id,
                "invoice_line_ids": [
                    Command.create(
                        {"product_id": cls.product.id, "quantity": 1, "price_unit": 1_000, "tax_ids": [Command.clear()]}
                    )
                ],
            }
        )
        cls.invoice.action_post()

    def test_a_lowering_adjustment_is_in_the_currency_of_the_invoice(self):
        credit = self.invoice.action_adjust(-100)

        self.assertEqual(credit.currency_id, self.usd)
        self.assertEqual(credit.amount_total, 100)
        self.assertEqual(self.invoice.amount_residual, 900)
        self.assertEqual(self.invoice.amount_owed, 900)

    def test_a_raising_adjustment_is_in_the_currency_of_the_invoice(self):
        raised = self.invoice.action_adjust(100)

        self.assertEqual(raised.currency_id, self.usd)
        self.assertEqual(raised.amount_residual, 100)
        self.assertEqual(self.invoice.amount_owed, 1_100)
