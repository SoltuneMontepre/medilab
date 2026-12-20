# The demo registration and designation are certificates now, under names of their kind. Their records load without
# updates, so their external ids are renamed here; the laboratory's upgrade already moved them to the certificate model.
RENAMED = {
    "demo_quality_registration_valid": "demo_accreditation_certificate_designation",
    "demo_quality_registration_expired": "demo_accreditation_certificate_environmental_monitoring",
}


def migrate(cr, _version):
    for old, new in RENAMED.items():
        cr.execute(
            """
            UPDATE ir_model_data SET name = %s
             WHERE module = 'sol_demo' AND name = %s
               AND NOT EXISTS (SELECT 1 FROM ir_model_data WHERE module = 'sol_demo' AND name = %s)
            """,
            [new, old, new],
        )
    # The demo data states their scope lines; the lines the laboratory's upgrade derived from their ways go.
    cr.execute(
        """
        DELETE FROM medilab_accreditation_scope_line
         WHERE certificate_id IN (
               SELECT res_id FROM ir_model_data
                WHERE module = 'sol_demo' AND model = 'medilab.accreditation.certificate' AND name = ANY(%s))
           AND id NOT IN (
               SELECT res_id FROM ir_model_data WHERE module = 'sol_demo' AND model = 'medilab.accreditation.scope.line')
        """,
        [list(RENAMED.values())],
    )
