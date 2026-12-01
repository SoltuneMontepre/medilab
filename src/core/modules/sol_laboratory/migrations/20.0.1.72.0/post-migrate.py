import json

from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY, MODEL_RES_LANG

# The notes of emails, which were written in the language of the mail queue before they were kept in every language.
EMAIL_NOTES = ("Email sent: %s", "Email not sent: %s")


def migrate(cr, _version):
    # Entries refuse every write, so the upgrade writes the table directly.
    env = api.Environment(cr, SUPERUSER_ID, {})
    table = SQL.identifier(env[MODEL_AUDIT_ENTRY]._table)
    langs = [code for code, _name in env[MODEL_RES_LANG].get_installed()]
    for source in EMAIL_NOTES:
        prefixes = {lang: env(context={"lang": lang})._(source).split("%s")[0] for lang in langs}
        cr.execute(
            SQL(
                "SELECT id, note->>'en_US' FROM %s WHERE note->>'en_US' LIKE ANY(%s)",
                table,
                [f"%{prefix}%" for prefix in set(prefixes.values())],
            )
        )
        for entry_id, note in cr.fetchall():
            written = next(prefix for prefix in prefixes.values() if prefix in note)
            head, _found, rest = note.partition(written)
            texts = {lang: f"{head}{prefix}{rest}" for lang, prefix in prefixes.items()}
            cr.execute(SQL("UPDATE %s SET note = %s::jsonb WHERE id = %s", table, json.dumps(texts), entry_id))
