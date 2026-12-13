from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_sample_portions import seed_sample_portions


def migrate(cr, _version):
    # Samples came to be split into portions for their departments after an older demo database was created: the
    # samples two departments test get their portions, as on a new demo database.
    seed_sample_portions(api.Environment(cr, SUPERUSER_ID, {}))
