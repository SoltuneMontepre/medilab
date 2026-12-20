from odoo.addons.sol_laboratory.constants.models import MODEL_IR_UI_VIEW
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# The result's text is now its description, and the screens that entered a text enter the result by its kind.
CHANGED = [
    ("ir.model.fields", "field_medilab_test_result__value_text"),
    (MODEL_IR_UI_VIEW, "view_medilab_test_result_form"),
    (MODEL_IR_UI_VIEW, "portal_my_dispatch"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
