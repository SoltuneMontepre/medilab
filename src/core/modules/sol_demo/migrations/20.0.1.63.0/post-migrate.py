from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_portal_bell import seed_portal_bell


def migrate(cr, _version):
    # The portal bell came after an older demo database was created.
    env = api.Environment(cr, SUPERUSER_ID, {})
    seed_portal_bell(env)
