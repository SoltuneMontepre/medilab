from pathlib import Path

from odoo import fields
from odoo.modules.module import load_script
from odoo.tests import tagged

from .order_case import OrderCase

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


@tagged("post_install", "-at_install")
class TestOrderApprovalMigration(OrderCase):
    """Upgrading from the order approval leaves confirmed orders counted from their confirmation."""

    def migrate(self):
        self.env.flush_all()
        load_script(str(MIGRATIONS / "20.0.1.9.0" / "post-migrate.py"), "order_approval_post").migrate(
            self.env.cr, "20.0.1.8.0"
        )
        self.env.invalidate_all()

    def test_a_confirmed_order_counts_from_its_order_date_in_the_confirmed_stage(self):
        confirmed = self.make_confirmed_order()
        completed = self.make_order([(self.lead_product, 1)], status="completed", user_id=self.sales.id)
        draft = self.make_quotable_order()
        self.env.flush_all()
        self.env.cr.execute(
            """
            UPDATE sale_order SET confirmed_at = NULL, pipeline_stage = 'accepted', date_order = '2026-09-05 08:00:00',
                   accepted_at = '2026-09-04 08:00:00'
             WHERE id IN %s
            """,
            (tuple((confirmed | completed).ids),),
        )

        self.migrate()

        for order in (confirmed, completed):
            self.assertEqual(order.confirmed_at, fields.Datetime.to_datetime("2026-09-05 08:00:00"))
        self.assertEqual(confirmed.pipeline_stage, "confirmed")
        self.assertFalse(draft.confirmed_at)
        self.assertEqual(draft.pipeline_stage, "draft")

    def test_a_confirmation_never_counts_from_before_the_acceptance(self):
        order = self.make_confirmed_order()
        self.env.flush_all()
        self.env.cr.execute(
            """
            UPDATE sale_order SET confirmed_at = NULL, date_order = '2026-09-01 08:00:00', accepted_at = '2026-09-04 08:00:00'
             WHERE id = %s
            """,
            (order.id,),
        )

        self.migrate()

        self.assertEqual(order.confirmed_at, fields.Datetime.to_datetime("2026-09-04 08:00:00"))

    def test_the_table_of_the_rejection_wizard_is_dropped(self):
        self.env.cr.execute("CREATE TABLE IF NOT EXISTS medilab_order_reject (id serial PRIMARY KEY)")

        self.migrate()

        self.env.cr.execute("SELECT to_regclass('medilab_order_reject')")
        self.assertEqual(self.env.cr.fetchone(), (None,))
