import secrets

# The bytes of a report's verification token; constants are not importable before the module loads.
TOKEN_BYTES = 16


# Every test report gets its own random verification token before the column becomes required and unique, so reports
# issued before the verification QR also have a verification page.
def migrate(cr, _version):
    cr.execute("ALTER TABLE medilab_test_report ADD COLUMN IF NOT EXISTS verification_token varchar")
    cr.execute("SELECT id FROM medilab_test_report WHERE verification_token IS NULL")
    for (report_id,) in cr.fetchall():
        cr.execute(
            "UPDATE medilab_test_report SET verification_token = %s WHERE id = %s",
            (secrets.token_urlsafe(TOKEN_BYTES), report_id),
        )
