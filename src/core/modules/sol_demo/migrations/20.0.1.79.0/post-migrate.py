from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_master_data import complete_master_data


def migrate(cr, _version):
    # The demo's master data was completed after an older demo database was created: the data files leave the records
    # they already created as they are, so the values they now give are filled in where they are still empty.
    complete_master_data(api.Environment(cr, SUPERUSER_ID, {}))
