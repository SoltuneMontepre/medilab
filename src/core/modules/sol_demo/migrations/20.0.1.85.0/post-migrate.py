from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_master_data import use_vietnamese


def migrate(cr, _version):
    # The demo users start in Vietnamese since an older demo database was created with most of them in English.
    use_vietnamese(api.Environment(cr, SUPERUSER_ID, {}))
