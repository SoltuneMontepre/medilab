from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

SUBTYPE = "mail.message.subtype"

# The Lab Head decides the moves testers ask for, so the notifications of a request and of its decision say so.
CHANGED = [
    (SUBTYPE, "event_machine_booking_proposed"),
    (SUBTYPE, "event_machine_booking_move_decided"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
