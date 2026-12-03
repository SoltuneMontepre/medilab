from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_USERS


def migrate(cr, _version):
    # The laboratory's people receive their notifications in the application; each can choose e-mail again in their
    # preferences afterwards.
    api.Environment(cr, SUPERUSER_ID, {})[MODEL_RES_USERS]._move_staff_to_inbox()
