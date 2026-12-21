from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.fields import Command

from odoo.addons.sol_laboratory.services.record_id import persisted_id

# The dispatch menus now need the permission to edit dispatches. An upgrade only adds a menu's new group, so the
# permission to read them, which sample delivery staff hold, is taken off here.
MENUS = (
    "sol_laboratory.menu_task_subcontract_dispatch",
    "sol_laboratory.menu_subcontract_dispatch",
    "sol_laboratory.menu_outsourcing_schedule",
)
READER_GROUP = "sol_laboratory.group_permission_subcontract_dispatch_read_all"


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    reader = env.ref(READER_GROUP, raise_if_not_found=False)
    if not reader:
        return
    for xmlid in MENUS:
        menu = env.ref(xmlid, raise_if_not_found=False)
        if menu:
            menu.write({"group_ids": [Command.unlink(persisted_id(reader))]})
