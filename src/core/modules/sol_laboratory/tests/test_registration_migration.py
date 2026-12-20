from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import tagged

from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_IR_CONFIG_PARAMETER,
    MODEL_JOB_RUN,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
    MODEL_SUBCONTRACTOR,
)
from odoo.addons.sol_laboratory.constants.settings import CERTIFICATE_WARNING_PARAMETER
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.117.0"
PRE_MIGRATE = MIGRATIONS / "pre-migrate.py"
POST_MIGRATE = MIGRATIONS / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestRegistrationMigration(MasterDataCase):
    """Before the upgrade, a designation covering the case's in-house lead way, offered on bottled water, and a second
    way with no sample type, a subcontracted way, and a registration whose code a certificate already holds."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bottled_water = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Bottled water"})
        cls.offer(cls.parameter, cls.bottled_water)
        cls.unoffered = cls.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": cls.create_parameter("Cadmium (Cd)", cls.group).id,
                "method_id": cls.method.id,
                "department_id": cls.department.id,
            }
        )
        cls.subcontracted = cls.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": cls.parameter.id,
                "method_id": cls.method.id,
                "subcontractor_id": cls.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"}).id,
            }
        )
        cls.env[MODEL_ACCREDITATION_CERTIFICATE].create({"code": "VILAS 9001"})

    def old_registrations(self):
        """The registration tables before the upgrade, for this test's transaction only."""
        cr = self.env.cr
        cr.execute(
            """
            CREATE TABLE medilab_quality_registration (
                id serial PRIMARY KEY, code varchar, name jsonb, kind varchar, issuing_authority varchar,
                report_mark varchar, valid_from date, valid_until date, active boolean, document_filename varchar,
                document_checksum varchar, document_missing boolean, create_uid integer, create_date timestamp,
                write_uid integer, write_date timestamp
            );
            CREATE TABLE medilab_quality_registration_parameter_method_rel (
                registration_id integer, parameter_method_id integer
            );
            ALTER TABLE medilab_accreditation_certificate DROP COLUMN name, DROP COLUMN kind, DROP COLUMN report_mark;
            """
        )
        cr.execute(
            """
            INSERT INTO medilab_quality_registration (code, name, kind, issuing_authority, report_mark, valid_until, active)
            VALUES ('007/2025/HN-KNTP', '{"en_US": "Food testing designation"}', 'designation', 'Department of Health',
                    '(b)', '2030-01-01', TRUE),
                   ('VILAS 9001', '{"en_US": "Same number"}', 'other', NULL, NULL, NULL, TRUE)
            RETURNING id
            """
        )
        designation_id, duplicate_id = (row[0] for row in cr.fetchall())
        cr.executemany(
            "INSERT INTO medilab_quality_registration_parameter_method_rel VALUES (%s, %s)",
            [(designation_id, way.id) for way in self.pair | self.unoffered | self.subcontracted],
        )
        cr.execute(
            """
            INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
            VALUES ('sol_demo', 'demo_registration_migrated', 'medilab.quality.registration', %s, TRUE)
            """,
            [designation_id],
        )
        self.env.invalidate_all()
        return designation_id, duplicate_id

    def migrate(self):
        load_script(str(PRE_MIGRATE), "pre_migrate").migrate(self.env.cr, "20.0.1.116.0")
        self.env.invalidate_all()

    def test_a_registration_becomes_a_record_of_its_kind_with_a_line_for_each_in_house_way(self):
        self.old_registrations()

        self.migrate()

        designation = self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("code", "=", "007/2025/HN-KNTP")])
        self.assertEqual(
            (designation.kind, designation.name, designation.issuing_body, designation.report_mark),
            ("designation", "Food testing designation", "Department of Health", "(b)"),
        )
        lines = designation.scope_line_ids
        self.assertEqual(len(lines), 2)
        offered = lines.filtered(lambda line: line.parameter_ids == self.parameter)
        self.assertEqual(offered.sample_type_ids, self.bottled_water)
        self.assertFalse(offered.to_confirm)
        self.assertTrue((lines - offered).to_confirm)

    def test_a_taken_fallback_number_is_told_apart_again(self):
        _designation_id, duplicate_id = self.old_registrations()
        self.env.cr.execute(
            "INSERT INTO medilab_accreditation_certificate (code, active) VALUES (%s, TRUE)",
            [f"VILAS 9001 ({duplicate_id})"],
        )

        self.migrate()

        duplicate = self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("name", "=", "Same number")])
        self.assertEqual(duplicate.code, f"VILAS 9001 ({duplicate_id}-2)")

    def test_a_warning_already_sent_keeps_its_key_under_the_certificate(self):
        designation_id, _duplicate_id = self.old_registrations()
        message = self.env["mail.message"].create(
            {"body": "Expires soon", "notification_key": f"quality_registration:{designation_id}:2030-01-01:soon"}
        )

        self.migrate()

        designation = self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("code", "=", "007/2025/HN-KNTP")])
        message.invalidate_recordset()
        self.assertEqual(message["notification_key"], f"certificate:{designation.id}:2030-01-01:soon")

    def test_a_registration_keeps_its_external_id_and_a_taken_number_is_told_apart(self):
        _designation_id, duplicate_id = self.old_registrations()

        self.migrate()

        designation = reference_as(self.env[MODEL_ACCREDITATION_CERTIFICATE], "sol_demo.demo_registration_migrated")
        self.assertEqual(designation._name, MODEL_ACCREDITATION_CERTIFICATE)
        self.assertEqual(designation.code, "007/2025/HN-KNTP")
        duplicate = self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("name", "=", "Same number")])
        self.assertEqual(duplicate.code, f"VILAS 9001 ({duplicate_id})")
        self.assertEqual(self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("code", "=", "VILAS 9001")]).kind, "accreditation")


@tagged("post_install", "-at_install")
class TestCertificateExpiryMigration(MasterDataCase):
    """Before the upgrade, the expiry warning of registrations: its setting in the stored settings view, its scheduled
    job with a finished run, its event and its warning days."""

    def old_expiry(self):
        cr = self.env.cr
        for old, new in (
            ("ir_cron_quality_registration_expiry", "ir_cron_certificate_expiry"),
            ("ir_cron_quality_registration_expiry_ir_actions_server", "ir_cron_certificate_expiry_ir_actions_server"),
            ("scheduled_job_quality_registration_expiry", "scheduled_job_certificate_expiry"),
            ("event_quality_registration_expiry", "event_certificate_expiry"),
            ("event_recipient_quality_registration_expiry", "event_recipient_certificate_expiry"),
        ):
            cr.execute("UPDATE ir_model_data SET name = %s WHERE module = 'sol_laboratory' AND name = %s", [old, new])
        job = self.env.ref("sol_laboratory.scheduled_job_quality_registration_expiry")
        cr.execute("UPDATE medilab_scheduled_job SET key = 'quality_registration.expiry' WHERE id = %s", [job.id])
        cr.execute(
            "UPDATE mail_message_subtype SET code = 'quality_registration.expiry' WHERE code = 'certificate.expiry'"
        )
        view = self.env.ref("sol_laboratory.res_config_settings_view_form_master_data")
        cr.execute(
            """
            UPDATE ir_ui_view SET arch_db = replace(arch_db::text, 'certificate_warning_days',
                                                    'quality_registration_warning_days')::jsonb
             WHERE id = %s
            """,
            [view.id],
        )
        self.env[MODEL_JOB_RUN].create({"job_id": job.id, "started_at": "2026-12-01 01:00:00", "status": "succeeded"})
        self.env[MODEL_IR_CONFIG_PARAMETER].set_str("sol_laboratory.quality_registration_warning_days", "10")
        self.env.invalidate_all()
        return job, view

    def upgrade(self):
        load_script(str(PRE_MIGRATE), "pre_migrate").migrate(self.env.cr, "20.0.1.116.0")
        self.env.invalidate_all()
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.116.0")
        self.env.invalidate_all()

    def test_the_stored_settings_view_names_the_renamed_setting(self):
        _job, view = self.old_expiry()

        self.upgrade()

        self.env.cr.execute("SELECT arch_db::text FROM ir_ui_view WHERE id = %s", [view.id])
        arch = assert_instance(self.env.cr.fetchone(), tuple)[0]
        self.assertIn("certificate_warning_days", arch)
        self.assertNotIn("quality_registration_warning_days", arch)

    def test_the_expiry_job_keeps_its_runs_under_its_new_key(self):
        job, _view = self.old_expiry()
        runs = self.env[MODEL_JOB_RUN].search([("job_id", "=", job.id)])

        self.upgrade()

        self.assertEqual(self.env.ref("sol_laboratory.scheduled_job_certificate_expiry"), job)
        self.assertEqual(job["key"], "certificate.expiry")
        self.assertTrue(runs)
        self.assertEqual(self.env[MODEL_JOB_RUN].search([("job_id", "=", job.id)]), runs)
        self.assertEqual(self.env.ref("sol_laboratory.event_certificate_expiry").code, "certificate.expiry")
        cron_code = assert_instance(self.env.ref("sol_laboratory.ir_cron_certificate_expiry")["code"], str)
        self.assertIn('"certificate.expiry"', cron_code)

    def test_the_warning_days_move_to_the_certificate_setting(self):
        self.old_expiry()

        self.upgrade()

        parameters = self.env[MODEL_IR_CONFIG_PARAMETER]
        self.assertEqual(parameters.get_str(CERTIFICATE_WARNING_PARAMETER), "10")
        self.assertFalse(parameters.get_str("sol_laboratory.quality_registration_warning_days"))
