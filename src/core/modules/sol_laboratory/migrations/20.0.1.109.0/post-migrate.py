from odoo.addons.sol_laboratory.constants.models import MODEL_IR_UI_VIEW
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# The records whose Vietnamese names the signature provider.
CHANGED = [
    ("ir.model.fields", "field_res_config_settings__digital_signing_enabled"),
    (MODEL_IR_UI_VIEW, "view_medilab_signing_certificate_list"),
    (MODEL_IR_UI_VIEW, "view_medilab_test_report_form"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
