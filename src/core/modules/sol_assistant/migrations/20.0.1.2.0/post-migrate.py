from odoo.api import SUPERUSER_ID
from odoo.tools import SQL
from odoo.tools.sql import column_exists


def migrate(cr, _version):
    if column_exists(cr, "medilab_person", "assistant_own_limit"):
        cr.execute(
            SQL(
                """
                INSERT INTO medilab_assistant_person_limit
                    (person_id, own_limit, daily_tokens, create_uid, create_date, write_uid, write_date)
                SELECT id, assistant_own_limit, assistant_daily_tokens, %s, now() at time zone 'UTC',
                       %s, now() at time zone 'UTC'
                  FROM medilab_person
                 WHERE assistant_own_limit OR assistant_daily_tokens <> 0
                ON CONFLICT (person_id) DO NOTHING
                """,
                SUPERUSER_ID,
                SUPERUSER_ID,
            )
        )
        cr.execute("ALTER TABLE medilab_person DROP COLUMN assistant_own_limit, DROP COLUMN assistant_daily_tokens")
    if column_exists(cr, "medilab_role", "assistant_profile"):
        cr.execute(
            SQL(
                """
                INSERT INTO medilab_assistant_role_profile
                    (role_id, profile, create_uid, create_date, write_uid, write_date)
                SELECT id, assistant_profile, %s, now() at time zone 'UTC', %s, now() at time zone 'UTC'
                  FROM medilab_role
                 WHERE assistant_profile IS NOT NULL
                ON CONFLICT (role_id) DO NOTHING
                """,
                SUPERUSER_ID,
                SUPERUSER_ID,
            )
        )
        cr.execute("ALTER TABLE medilab_role DROP COLUMN assistant_profile")
