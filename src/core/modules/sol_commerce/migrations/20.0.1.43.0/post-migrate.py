from odoo.addons.sol_laboratory.constants.models import MODEL_IR_UI_VIEW
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [
    (MODEL_IR_UI_VIEW, "view_order_form_medilab"),
    ("ir.model.fields", "field_sale_order__priority_review_status"),
    ("ir.model.fields.selection", "selection__sale_order__priority_approval_path__lab_head_review"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
