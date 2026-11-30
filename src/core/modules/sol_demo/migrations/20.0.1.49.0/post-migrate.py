from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id


def migrate(cr, _version):
    # Sales edits only its own orders; an older database still gives it Edit orders.
    env = api.Environment(cr, SUPERUSER_ID, {})
    role = reference_as(env[MODEL_ROLE], "sol_demo.demo_role_sales", raise_if_not_found=False)
    if role:
        role.permission_ids = [Command.unlink(persisted_id(env.ref("sol_commerce.permission_order_edit_all")))]
