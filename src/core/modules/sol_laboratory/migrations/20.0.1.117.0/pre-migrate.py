# Registrations and designations become records of the accreditation certificate model with their kind. Their tables
# are read here, before the model is gone; each covered in-house way of testing becomes a scope line with the sample
# types the way applies to, and a line without one is left to confirm.
OLD = "medilab.quality.registration"
NEW = "medilab.accreditation.certificate"
# The registration expiry becomes the certificate expiry: its records keep their history under their new external ids.
RENAMED_IDS = {
    "ir_cron_quality_registration_expiry": "ir_cron_certificate_expiry",
    "ir_cron_quality_registration_expiry_ir_actions_server": "ir_cron_certificate_expiry_ir_actions_server",
    "scheduled_job_quality_registration_expiry": "scheduled_job_certificate_expiry",
    "event_quality_registration_expiry": "event_certificate_expiry",
    "event_recipient_quality_registration_expiry": "event_recipient_certificate_expiry",
}
OLD_KEY = "quality_registration.expiry"
NEW_KEY = "certificate.expiry"


def migrate(cr, _version):
    # The setting of the expiry warning is renamed; the stored settings view still names the old field, which the
    # upgrade would refuse while it checks the views before loading the new one.
    cr.execute(
        """
        UPDATE ir_ui_view v
           SET arch_db = replace(v.arch_db::text, 'quality_registration_warning_days', 'certificate_warning_days')::jsonb
          FROM ir_model_data d
         WHERE d.module = 'sol_laboratory' AND d.model = 'ir.ui.view' AND d.res_id = v.id
           AND d.name = 'res_config_settings_view_form_master_data'
        """
    )
    _rename_expiry(cr)
    cr.execute("SELECT to_regclass('medilab_quality_registration')")
    if not cr.fetchone()[0]:
        return
    # A database upgraded from before registrations had a kind has no such column; its registrations become "other".
    cr.execute("ALTER TABLE medilab_quality_registration ADD COLUMN IF NOT EXISTS kind varchar")
    cr.execute(
        """
        ALTER TABLE medilab_accreditation_certificate
            ADD COLUMN IF NOT EXISTS name jsonb,
            ADD COLUMN IF NOT EXISTS kind varchar,
            ADD COLUMN IF NOT EXISTS report_mark varchar
        """
    )
    cr.execute("UPDATE medilab_accreditation_certificate SET kind = 'accreditation' WHERE kind IS NULL")
    cr.execute(
        """
        CREATE TABLE IF NOT EXISTS medilab_registration_certificate_map (
            registration_id integer PRIMARY KEY,
            certificate_id integer NOT NULL
        )
        """
    )
    cr.execute(
        """
        SELECT r.id FROM medilab_quality_registration r
         WHERE NOT EXISTS (SELECT 1 FROM medilab_registration_certificate_map m WHERE m.registration_id = r.id)
         ORDER BY r.id
        """
    )
    for (registration_id,) in cr.fetchall():
        cr.execute(
            """
            INSERT INTO medilab_accreditation_certificate (
                code, name, kind, issuing_body, report_mark, valid_from, valid_until, active, renewal_pending,
                document_filename, document_checksum, document_missing, create_uid, create_date, write_uid, write_date
            )
            SELECT %s,
                   r.name, COALESCE(r.kind, 'other'), r.issuing_authority, r.report_mark, r.valid_from, r.valid_until,
                   COALESCE(r.active, TRUE), FALSE, r.document_filename, r.document_checksum, r.document_missing,
                   r.create_uid, r.create_date, r.write_uid, r.write_date
              FROM medilab_quality_registration r
             WHERE r.id = %s
            RETURNING id
            """,
            [_free_code(cr, registration_id), registration_id],
        )
        certificate_id = cr.fetchone()[0]
        cr.execute(
            "INSERT INTO medilab_registration_certificate_map (registration_id, certificate_id) VALUES (%s, %s)",
            [registration_id, certificate_id],
        )
        _copy_scope(cr, registration_id, certificate_id)
    _repoint(cr)


def _free_code(cr, registration_id):
    """The registration's code, or, when a certificate already holds it, the code followed by the registration's id and,
    if that is taken too, a counter."""
    cr.execute("SELECT code FROM medilab_quality_registration WHERE id = %s", [registration_id])
    code = cr.fetchone()[0]
    candidates = [code, f"{code} ({registration_id})"]
    attempt = 2
    while True:
        for candidate in candidates:
            cr.execute("SELECT 1 FROM medilab_accreditation_certificate WHERE code = %s", [candidate])
            if not cr.fetchone():
                return candidate
        candidates = [f"{code} ({registration_id}-{attempt})"]
        attempt += 1


def _copy_scope(cr, registration_id, certificate_id):
    """One scope line per covered in-house way: its method, its parameter and the sample types it applies to."""
    cr.execute(
        """
        SELECT way.id, way.method_id, way.parameter_id
          FROM medilab_quality_registration_parameter_method_rel rel
          JOIN medilab_parameter_method way ON way.id = rel.parameter_method_id
         WHERE rel.registration_id = %s AND way.subcontractor_id IS NULL
         ORDER BY way.id
        """,
        [registration_id],
    )
    for way_id, method_id, parameter_id in cr.fetchall():
        cr.execute(
            """
            SELECT DISTINCT sample_type_id FROM medilab_parameter_method_sample_type
             WHERE parameter_method_id = %s AND sample_type_id IS NOT NULL
            """,
            [way_id],
        )
        sample_type_ids = [row[0] for row in cr.fetchall()]
        cr.execute(
            """
            INSERT INTO medilab_accreditation_scope_line (certificate_id, method_id, to_confirm, create_date, write_date)
            VALUES (%s, %s, %s, now() at time zone 'UTC', now() at time zone 'UTC')
            RETURNING id
            """,
            [certificate_id, method_id, not parameter_id or not sample_type_ids],
        )
        line_id = cr.fetchone()[0]
        if parameter_id:
            cr.execute(
                "INSERT INTO medilab_accreditation_scope_line_parameter_rel (line_id, parameter_id) VALUES (%s, %s)",
                [line_id, parameter_id],
            )
        for sample_type_id in sample_type_ids:
            cr.execute(
                """
                INSERT INTO medilab_accreditation_scope_line_sample_type_rel (line_id, sample_type_id)
                VALUES (%s, %s)
                """,
                [line_id, sample_type_id],
            )


def _repoint(cr):
    """Point what referred to a registration at its certificate: external ids, files, chatter and the audit trail."""
    mapping = "SELECT registration_id, certificate_id FROM medilab_registration_certificate_map"
    cr.execute(
        f"""
        UPDATE ir_model_data d SET model = %(new)s, res_id = m.certificate_id
          FROM ({mapping}) m
         WHERE d.model = %(old)s AND d.res_id = m.registration_id
        """,
        {"old": OLD, "new": NEW},
    )
    cr.execute(
        f"""
        UPDATE ir_attachment a SET res_model = %(new)s, res_id = m.certificate_id
          FROM ({mapping}) m
         WHERE a.res_model = %(old)s AND a.res_id = m.registration_id
        """,
        {"old": OLD, "new": NEW},
    )
    for table, model_column, id_column in (
        ("mail_message", "model", "res_id"),
        ("mail_activity", "res_model", "res_id"),
        ("medilab_audit_entry", "document_model", "document_id"),
    ):
        cr.execute(
            f"""
            UPDATE {table} t SET {model_column} = %(new)s, {id_column} = m.certificate_id
              FROM ({mapping}) m
             WHERE t.{model_column} = %(old)s AND t.{id_column} = m.registration_id
            """,
            {"old": OLD, "new": NEW},
        )
    # A warning already sent keeps its key under the certificate, so it is not sent a second time.
    cr.execute(
        f"""
        UPDATE mail_message t SET notification_key = 'certificate:' || m.certificate_id || substr(
                   t.notification_key, length('quality_registration:' || m.registration_id) + 1)
          FROM ({mapping}) m
         WHERE t.notification_key LIKE 'quality_registration:' || m.registration_id || ':%'
        """
    )
    cr.execute(
        "UPDATE mail_activity SET res_model_id = (SELECT id FROM ir_model WHERE model = %s) WHERE res_model = %s",
        [NEW, NEW],
    )
    # A follower already on the certificate keeps that place; the registration's own is then dropped with it.
    cr.execute(
        f"""
        UPDATE mail_followers f SET res_model = %(new)s, res_id = m.certificate_id
          FROM ({mapping}) m
         WHERE f.res_model = %(old)s AND f.res_id = m.registration_id
           AND NOT EXISTS (
               SELECT 1 FROM mail_followers o
                WHERE o.res_model = %(new)s AND o.res_id = m.certificate_id AND o.partner_id = f.partner_id)
        """,
        {"old": OLD, "new": NEW},
    )
    cr.execute("DELETE FROM mail_followers WHERE res_model = %s", [OLD])
    cr.execute("UPDATE ir_filters SET model_id = %s WHERE model_id = %s", [NEW, OLD])
    # The trail of a registration names its authority by the certificate's field.
    cr.execute(
        f"""
        UPDATE medilab_audit_change c SET field_name = 'issuing_body'
          FROM medilab_audit_entry e, ({mapping}) m
         WHERE c.entry_id = e.id AND e.document_model = %s AND e.document_id = m.certificate_id
           AND c.field_name = 'issuing_authority'
        """,
        [NEW],
    )


def _rename_expiry(cr):
    """Give the cron, scheduled job, event and recipient of the registration expiry the external ids and keys of the
    certificate expiry, and drop the warnings still queued for registrations."""
    for old, new in RENAMED_IDS.items():
        cr.execute(
            """
            UPDATE ir_model_data SET name = %s
             WHERE module = 'sol_laboratory' AND name = %s
               AND NOT EXISTS (SELECT 1 FROM ir_model_data WHERE module = 'sol_laboratory' AND name = %s)
            """,
            [new, old, new],
        )
    cr.execute("UPDATE medilab_scheduled_job SET key = %s WHERE key = %s", [NEW_KEY, OLD_KEY])
    cr.execute("UPDATE ir_act_server SET code = replace(code, %s, %s) WHERE code LIKE %s", [OLD_KEY, NEW_KEY, f"%{OLD_KEY}%"])
    cr.execute(
        "UPDATE mail_message_subtype SET code = %s, res_model = %s WHERE code = %s", [NEW_KEY, NEW, OLD_KEY]
    )
    cr.execute(
        "DELETE FROM medilab_job_item WHERE document_model = %s OR item_key LIKE %s",
        [OLD, "quality_registration:%"],
    )
