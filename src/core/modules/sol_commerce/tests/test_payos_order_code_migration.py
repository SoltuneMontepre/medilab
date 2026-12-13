from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import tagged

from .invoicing_case import InvoicingCase, post_legacy_advance_invoice
from odoo.addons.sol_commerce.constants.xml_ids import PAYOS_ORDER_SEQUENCE
from odoo.addons.sol_commerce.models.invoicing.payment_transaction_order_code import DATABASE_CREATED_PARAMETER
from odoo.addons.sol_commerce.models.invoicing.scheduled_job import PAYOS_LINK_EXISTS, PAYOS_LINK_MISMATCH

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.42.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestPayosOrderCodeMigration(InvoicingCase):
    """Upgrading a database that started at the order codes of the one it replaced moves it past them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("sol_commerce.payment_provider_payos").is_published = True
        cls.env.ref("sol_commerce.payment_method_payos_qr").active = True
        cls.invoice = post_legacy_advance_invoice(cls.order)
        cls.transactions = cls.env["payment.transaction"]
        cls.sequence = cls.env.ref(PAYOS_ORDER_SEQUENCE)

    def migrate(self):
        self.env.flush_all()
        load_script(str(POST_MIGRATE), "payos_order_codes_post").migrate(self.env.cr, "20.0.1.41.0")
        self.env.invalidate_all()

    def link(self, status: str, error: str | None = None):
        """A draft link whose call ended with this status."""
        transaction = self.transactions._create_payos_transaction(self.invoice)
        item = self.env["medilab.job.item"].search(
            [("item_key", "=", transaction.reference), ("job_id.key", "=", "payos.calls")]
        )
        item.write({"status": status, "last_error": error})
        return transaction

    def test_the_upgrade_moves_the_codes_up_and_gives_up_the_stuck_draft(self):
        self.env["ir.config_parameter"].set_str(DATABASE_CREATED_PARAMETER, "2026-12-07 04:00:00")
        self.sequence.write({"number_next": 100_003})
        stuck = self.link("failed", PAYOS_LINK_MISMATCH)
        self.assertEqual(stuck.reference, "100003")
        watched = self.link("failed", PAYOS_LINK_EXISTS)
        waiting = self.link("pending")
        opened = self.link("done")
        opened.with_context(payment_safe_write=True).write({"payos_checkout_url": "https://pay.example/open"})
        opened.with_context(payment_safe_write=True)._set_pending()

        self.migrate()

        self.assertEqual(self.sequence.number_next_actual, 29_390_400)
        self.assertEqual((stuck.state, stuck.payos_link_closed), ("error", True))
        self.assertEqual(stuck.state_message, "PayOS could not create the payment link 100003")
        self.assertFalse(self.transactions._payos_link("100003"))
        self.assertEqual((watched.state, waiting.state, opened.state), ("draft", "draft", "pending"))

        # The customer's next click no longer finds the stuck draft, and its link takes a code of the new start.
        watched.with_context(payment_safe_write=True)._set_canceled()
        waiting.with_context(payment_safe_write=True)._set_canceled()
        opened.with_context(payment_safe_write=True)._set_canceled()
        fresh = self.transactions.portal_start_payos(self.invoice)
        self.assertEqual((fresh.state, fresh.reference), ("draft", "29390400"))

    def test_the_upgrade_keeps_a_sequence_that_is_already_past_the_start(self):
        self.env["ir.config_parameter"].set_str(DATABASE_CREATED_PARAMETER, "2026-12-07 04:00:00")
        self.sequence.write({"number_next": 29_400_000})

        self.migrate()
        self.migrate()

        self.assertEqual(self.sequence.number_next_actual, 29_400_000)
