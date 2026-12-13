from odoo import api, fields
from odoo.api import SUPERUSER_ID


def migrate(cr, _version):
    # An upgrade does not apply machine_booking.xml's second record of a handover it has just created, so Microbiology
    # receives the urgent coliforms sample here, as a new demo database does once INC-02's booking exists.
    env = api.Environment(cr, SUPERUSER_ID, {})
    handover = env.ref("sol_demo.demo_sample_handover_coliforms_urgent", raise_if_not_found=False)
    if handover and not handover.received_at:
        handover.write(
            {
                "received_at": fields.Datetime.now(),
                "received_by_id": env.ref("sol_demo.demo_person_head_of_microbiology").id,
            }
        )
