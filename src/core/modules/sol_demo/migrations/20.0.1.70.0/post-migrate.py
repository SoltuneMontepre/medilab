from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_preemptions import seed_preemptions
from odoo.addons.sol_demo.demo_signatures import close_signing_windows, seed_signatures


def migrate(cr, _version):
    # The Lab Head came to preempt bookings for priority work after an older demo database was created: it gets the
    # example of a preempted booking and its order's warning, received and handed over as on a new demo database.
    env = api.Environment(cr, SUPERUSER_ID, {})
    seed_signatures(env)
    try:
        seed_preemptions(env)
    finally:
        close_signing_windows(env)
