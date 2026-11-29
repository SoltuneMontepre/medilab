from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id

# Sales sees on the order which tests wait for the customer's agreement, and reads no plan revision.
SALES_ROLE = "sol_demo.demo_role_sales"
REVISION_PERMISSIONS = (
    "sol_laboratory.permission_plan_revision_read_all",
    "sol_laboratory.permission_plan_revision_move_read_all",
)


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    role = reference_as(env[MODEL_ROLE], SALES_ROLE, raise_if_not_found=False)
    if role:
        role.permission_ids = [Command.unlink(persisted_id(env.ref(xml_id))) for xml_id in REVISION_PERMISSIONS]
