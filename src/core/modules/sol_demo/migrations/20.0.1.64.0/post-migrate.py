from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_dispatch_notices import seed_dispatch_notices


def migrate(cr, _version):
    # The subcontractor's notices came after an older demo database was created.
    env = api.Environment(cr, SUPERUSER_ID, {})
    seed_dispatch_notices(env)
