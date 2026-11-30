from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_signatures import close_signing_windows, seed_signatures


def migrate(cr, _version):
    # Signing needs a kept signature and a signing authenticator, which the demo people of an older database lack.
    env = api.Environment(cr, SUPERUSER_ID, {})
    seed_signatures(env)
    close_signing_windows(env)
