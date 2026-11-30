from psycopg2 import sql

from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_phones import seed_phones
from odoo.addons.sol_laboratory.constants.models import MODEL_MOBILE_DEVICE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# The demo push tokens: the phone each belongs to and whether it is on.
TOKENS = {
    "demo_mobile_device_active": ("sales_phone", True),
    "demo_mobile_device_off": ("tester_old_phone", False),
    "demo_mobile_device_failed": ("sales_tablet", True),
    "demo_mobile_device_sample_delivery_staff": ("sample_delivery_staff_phone", True),
}


def migrate(cr, _version):
    # The Laboratory upgrade gave each demo push token a signed-out phone of its own; the demo data now names the
    # demo phones, which are signed in here.
    env = api.Environment(cr, SUPERUSER_ID, {})
    replacements = {}
    for xml_id, (phone, active) in TOKENS.items():
        token = reference_as(env[MODEL_MOBILE_DEVICE], f"sol_demo.{xml_id}", raise_if_not_found=False)
        if not token:
            continue
        token = token.with_context(active_test=False)
        placeholder = token.laboratory_device_id
        phone_id = env.ref(f"sol_demo.demo_laboratory_device_{phone}").id
        if placeholder.client_uid and placeholder.client_uid.startswith("push-token-"):
            replacements[placeholder.id] = phone_id
        token.write({"laboratory_device_id": phone_id, "active": active})
    if replacements:
        # The tokens' new phones reach the database before their placeholders are deleted, which would cascade to them.
        env.flush_all()
        _move_references(cr, replacements)
        cr.execute("DELETE FROM medilab_laboratory_device WHERE id IN %s", [tuple(replacements)])
    seed_phones(env)


def _move_references(cr, replacements):
    """Point what a placeholder did, such as signing a handover or uploading a file, at the phone that replaces it."""
    cr.execute(
        """
        SELECT c.conrelid::regclass::text, a.attname
          FROM pg_constraint c
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
         WHERE c.contype = 'f' AND c.confrelid = 'medilab_laboratory_device'::regclass
        """
    )
    for table, column in cr.fetchall():
        for placeholder_id, phone_id in replacements.items():
            cr.execute(
                sql.SQL("UPDATE {} SET {} = %s WHERE {} = %s").format(
                    sql.Identifier(table), sql.Identifier(column), sql.Identifier(column)
                ),
                [phone_id, placeholder_id],
            )
