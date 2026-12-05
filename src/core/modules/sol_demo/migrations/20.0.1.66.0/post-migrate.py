from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_orders import seed_report_payments, seed_request_orders
from odoo.addons.sol_demo.demo_report_delivery import seed_report_deliveries
from odoo.addons.sol_demo.demo_signatures import close_signing_windows, seed_signatures


def migrate(cr, _version):
    # Sales came to start report deliveries after an older demo database was created: its reports in every step of a
    # delivery get the orders and payments every demo report has. The demo people sign them without a code, as on a
    # new demo database.
    env = api.Environment(cr, SUPERUSER_ID, {})
    seed_signatures(env)
    try:
        seed_report_deliveries(env)
        seed_request_orders(env)
        seed_report_payments(env)
    finally:
        close_signing_windows(env)
