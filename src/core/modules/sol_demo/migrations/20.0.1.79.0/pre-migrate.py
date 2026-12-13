from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_master_data import adopt_packages


def migrate(cr, _version):
    # The surface water package came after an older demo database was created. A package a person made with its code
    # takes its XML id before the data files load, so they do not create a second one.
    adopt_packages(api.Environment(cr, SUPERUSER_ID, {}))
