from odoo import api
from odoo.api import SUPERUSER_ID


def migrate(cr, _version):
    # A VietQR code needs the laboratory's city, which an older demo company lacks.
    env = api.Environment(cr, SUPERUSER_ID, {})
    partner = env.ref("base.main_partner")
    if not partner.city:
        partner.city = "Ho Chi Minh City"
