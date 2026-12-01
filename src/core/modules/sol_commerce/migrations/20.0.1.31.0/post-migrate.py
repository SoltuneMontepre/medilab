from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# Views whose Vietnamese changed: the salesperson and VAT use the glossary terms, and missing payments are posted.
CHANGED = [
    ("ir.model.fields", "field_sale_order__catalog_total"),
    ("ir.ui.view", "payment_request_summary"),
    ("ir.ui.view", "portal_invoice_pay"),
    ("ir.ui.view", "quotation_page"),
    ("ir.ui.view", "view_medilab_reconciliation_day_form"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
