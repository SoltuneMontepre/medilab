from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE_SUBTYPE, MODEL_RES_GROUPS
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [
    (MODEL_RES_GROUPS, "group_role_lab_head"),
    (MODEL_MAIL_MESSAGE_SUBTYPE, "event_machine_booking_move_decided"),
    (MODEL_MAIL_MESSAGE_SUBTYPE, "event_machine_booking_preempted"),
    ("ir.model.fields", "field_medilab_sample_test__is_lab_head"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
