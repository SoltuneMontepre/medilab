from odoo.tools import SQL


def migrate(cr, version):
    """The demo invoices of orders paid in full were made without their kind, so the portal titled them pro forma.
    They bill the whole order, as a final invoice does."""
    if not version:
        return
    cr.execute(
        SQL(
            "UPDATE account_move SET invoice_kind = 'final' "
            "WHERE move_type = 'out_invoice' AND invoice_kind IS NULL AND order_id IS NOT NULL"
        )
    )
