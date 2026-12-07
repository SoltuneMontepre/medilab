from pathlib import Path

from odoo import models
from odoo.modules.module import load_script
from odoo.tests import tagged

from .request_case import RequestCase

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.98.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestRejectedSampleTestsMigration(RequestCase):
    """Before a sample rejected at the customer's site cancelled its tests, they stayed waiting."""

    def test_the_waiting_tests_of_a_rejected_sample_are_cancelled_and_other_samples_keep_theirs(self):
        self.request.action_confirm()
        rejected = self.sample
        models.BaseModel.write(rejected, {"status": "rejected", "condition": "unusable", "condition_note": "Leaked"})
        expected = self.create_request().sample_ids

        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.97.0")
        self.env.invalidate_all()

        self.assertEqual(set(rejected.test_ids.mapped("status")), {"cancelled"})
        self.assertTrue(all(rejected.test_ids.mapped("cancelled_at")))
        self.assertEqual(set(expected.test_ids.mapped("status")), {"waiting"})
