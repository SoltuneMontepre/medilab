from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.fields import Command

from odoo.addons.sol_demo.demo_turnarounds import restore_turnarounds
from odoo.addons.sol_laboratory.constants.models import MODEL_NOTIFICATION_EVENT_RECIPIENT, MODEL_ROLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    restore_turnarounds(env)

    # The new role recipients are loaded from XML during the upgrade.
    recipient = reference_as(
        env[MODEL_NOTIFICATION_EVENT_RECIPIENT],
        "sol_demo.demo_notification_event_recipient_department",
        raise_if_not_found=False,
    )
    if (
        recipient
        and recipient.event_id == env.ref("sol_commerce.event_invoice_overdue")
        and recipient.department_id == env.ref("sol_demo.demo_hr_department_chemistry", raise_if_not_found=False)
    ):
        recipient.unlink()

    role = reference_as(env[MODEL_ROLE], "sol_demo.demo_role_sample_delivery_staff", raise_if_not_found=False)
    permission = env.ref("sol_laboratory.permission_sample_edit_all")
    if role and permission in role.permission_ids:
        role.permission_ids = [Command.unlink(persisted_id(permission))]
