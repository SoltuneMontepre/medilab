from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

VIEW = "ir.ui.view"

# Records whose Vietnamese changed: the salesperson and VAT use the glossary terms, missing payments are posted and
# the catalog total is a total at list prices.
CHANGED = [
    ("ir.model.fields", "field_sale_order__catalog_total"),
    (VIEW, "payment_request_summary"),
    (VIEW, "portal_invoice_pay"),
    (VIEW, "quotation_page"),
    (VIEW, "view_medilab_reconciliation_day_form"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
