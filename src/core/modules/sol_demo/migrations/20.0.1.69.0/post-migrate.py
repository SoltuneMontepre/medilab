from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_move_requests import seed_move_requests


def migrate(cr, _version):
    # Testers came to ask the Lab Head to move their reserved bookings after an older demo database was created: it gets
    # a move waiting for the Lab Head and a refused one, as a new demo database has.
    seed_move_requests(api.Environment(cr, SUPERUSER_ID, {}))
