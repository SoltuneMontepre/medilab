from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import tagged
from odoo.tools.sql import column_exists

from .request_case import RequestCase
from .signing_ready import sign_shown
from odoo.addons.sol_laboratory.constants.models import MODEL_EXPECTED_SAMPLING
from odoo.addons.sol_laboratory.constants.xml_ids import OTHER_PACKAGING_TYPE

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.95.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestPackagingTypeMigration(RequestCase):
    """Before packaging types, staff typed the amount handed over and received, such as "2 bottles of 1 L", and any
    excess material: a signed record handed two bottles of a sample over, which arrived, and another sample waits on a
    draft record, not recorded yet."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for number in (1, 2):
            cls.env[MODEL_EXPECTED_SAMPLING].create({"sample_id": cls.sample.id, "group_number": number})
        cls.signed = cls.handover_for(cls.sample)
        sign_shown(cls.signed, b"signature-bytes")
        cls.waiting = cls.create_request().sample_ids
        cls.draft = cls.handover_for(cls.waiting)
        cls.cr.execute(
            """
            ALTER TABLE medilab_handover_record_sample
                ADD COLUMN quantity varchar,
                ADD COLUMN excess_material varchar;
            ALTER TABLE medilab_sample ADD COLUMN received_quantity varchar;
            UPDATE medilab_handover_record_sample
               SET quantity = '2 bottles of 1 L', excess_material = '300 mL more than required',
                   packaging_type_id = NULL
             WHERE id = %(signed)s;
            UPDATE medilab_handover_record_sample SET condition = NULL, packaging_type_id = NULL WHERE id = %(draft)s;
            UPDATE medilab_sample SET received_quantity = '2 bottles of 1 L', status = 'received' WHERE id = %(sample)s;
            """,
            {"signed": cls.signed.sample_ids.id, "draft": cls.draft.sample_ids.id, "sample": cls.sample.id},
        )
        cls.env.invalidate_all()

    def migrate(self):
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.93.0")
        self.env.invalidate_all()

    def test_recorded_lines_and_receipts_take_the_other_type_and_keep_their_counts_only_once(self):
        other = self.env.ref(OTHER_PACKAGING_TYPE)

        for run in (1, 2):
            with self.subTest(run=run):
                self.migrate()

                line = self.signed.sample_ids
                self.assertEqual((line.actual_count, line.packaging_type_id), (2, other))
                self.assertFalse(self.draft.sample_ids.packaging_type_id)
                self.assertEqual((self.sample.received_count, self.sample.packaging_type_id), (2, other))
                self.assertFalse(self.waiting.received_count or self.waiting.packaging_type_id)
                self.assertFalse(column_exists(self.env.cr, "medilab_sample", "received_quantity"))
                for column in ("quantity", "excess_material"):
                    self.assertFalse(column_exists(self.env.cr, "medilab_handover_record_sample", column))
