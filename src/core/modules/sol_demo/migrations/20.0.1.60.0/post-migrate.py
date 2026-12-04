from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_priority_reviews import seed_priority_reviews


def migrate(cr, _version):
    # Priority requests waiting for the Head of Laboratory came after an older demo database was created.
    env = api.Environment(cr, SUPERUSER_ID, {})
    seed_priority_reviews(env)
