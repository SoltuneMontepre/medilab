from pathlib import Path

from odoo import fields, models
from odoo.modules.module import load_script
from odoo.tests import tagged

from .audit_case import AuditLookup
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.82.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestDraftRequestReceiptMigration(AuditLookup, RequestCase):
    """Before receiving the samples of a draft test request was refused, staff received, rejected or held some."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.received = cls.wrongly("received", "good", received_at=fields.Datetime.now())
        cls.rejected = cls.wrongly("rejected", "unusable", condition_note="The bottle leaked")
        cls.held = cls.wrongly("on_hold", "insufficient")
        cls.labelled = cls.wrongly("received", "good", label_printed_at=fields.Datetime.now())

    @classmethod
    def wrongly(cls, status, condition, **values):
        """A sample of a new draft request that was given the status on arrival."""
        sample = cls.create_request().sample_ids
        models.BaseModel.write(
            sample,
            {
                "status": status,
                "condition": condition,
                "received_count": 1,
                "packaging_type_id": cls.env.ref("sol_laboratory.packaging_type_bottle").id,
                "storage_location": "Fridge 2",
                "received_by_id": cls.env.ref(ADMINISTRATOR_PERSON).id,
                **values,
            },
        )
        return sample

    def migrate(self):
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.79.0")
        self.env.invalidate_all()

    def test_samples_of_a_draft_request_are_expected_again_with_an_audit_entry_unless_labelled_and_only_once(self):
        kept = self.wrongly("received", "good")
        kept.request_id.action_confirm()

        for run in (1, 2):
            with self.subTest(run=run):
                self.migrate()

                for sample in self.received | self.rejected | self.held:
                    self.assertEqual(sample.status, "expected")
                    self.assertEqual(sample.physical_state, "liquid")
                    self.assertFalse(
                        sample.received_at
                        or sample.received_by_id
                        or sample.received_count
                        or sample.packaging_type_id
                        or sample.condition
                        or sample.condition_note
                        or sample.storage_location
                    )
                    self.assertEqual(sample.request_id.status, "draft")
                self.assertEqual((self.labelled.status, self.labelled.condition), ("received", "good"))
                self.assertEqual((kept.status, kept.condition), ("received", "good"))
                entry = self.entries(self.received, "edit")
                self.assertEqual(len(entry), 1)
                self.assertIn("status", self.changes(entry))
                self.assertFalse(self.entries(self.labelled | kept, "edit"))
