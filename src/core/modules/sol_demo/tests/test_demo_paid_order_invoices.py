from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_MOVE

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.57.0" / "post-migrate.py"
EARLIER_VERSION = "20.0.1.56.0"


@tagged("post_install", "-at_install")
class TestDemoPaidOrderInvoices(TransactionCase):
    def order_invoices(self):
        return self.env[MODEL_ACCOUNT_MOVE].search([("move_type", "=", "out_invoice"), ("order_id", "!=", False)])

    def test_every_demo_order_invoice_has_its_kind(self):
        invoices = self.order_invoices()

        self.assertTrue(invoices)
        self.assertFalse(invoices.filtered(lambda invoice: not invoice.invoice_kind))

    def test_upgrade_makes_an_order_invoice_without_a_kind_final(self):
        invoice = self.order_invoices().filtered(lambda move: move.payment_state == "paid")[:1]
        self.env.cr.execute("UPDATE account_move SET invoice_kind = NULL WHERE id = %s", (invoice.id,))
        self.env.invalidate_all()

        load_script(str(POST_MIGRATE), "demo_paid_order_invoices_post").migrate(self.env.cr, EARLIER_VERSION)
        self.env.invalidate_all()

        self.assertEqual(invoice.invoice_kind, "final")
