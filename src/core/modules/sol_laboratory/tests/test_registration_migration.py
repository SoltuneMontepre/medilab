from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import tagged

from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
    MODEL_SUBCONTRACTOR,
)

PRE_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.117.0" / "pre-migrate.py"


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

    def test_a_registration_keeps_its_external_id_and_a_taken_number_is_told_apart(self):
        _designation_id, duplicate_id = self.old_registrations()

        self.migrate()

        designation = self.env.ref("sol_demo.demo_registration_migrated")
        self.assertEqual(designation._name, MODEL_ACCREDITATION_CERTIFICATE)
        self.assertEqual(designation.code, "007/2025/HN-KNTP")
        duplicate = self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("name", "=", "Same number")])
        self.assertEqual(duplicate.code, f"VILAS 9001 ({duplicate_id})")
        self.assertEqual(self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("code", "=", "VILAS 9001")]).kind, "accreditation")
