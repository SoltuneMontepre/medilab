from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_SAMPLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as


@tagged("post_install", "-at_install")
class TestDemoCollectionTrip(TransactionCase):
    """The collection trip in progress at Nước Sạch: its draft handover record lists both collecting samples, the
    1.5 L bottle not recorded at the site yet."""

    def test_the_draft_record_of_the_trip_lists_every_collecting_sample_of_its_request(self):
        record = reference_as(self.env[MODEL_HANDOVER_RECORD], "sol_demo.demo_handover_record_collecting")
        large = reference_as(self.env[MODEL_SAMPLE], "sol_demo.demo_sample_collecting_large")

        self.assertEqual(record.status, "draft")
        self.assertEqual(
            record.sample_ids.sample_id, record.request_id.sample_ids.filtered(lambda s: s.status == "collecting")
        )
        unrecorded = record.sample_ids.filtered(lambda line: line.sample_id == large)
        self.assertEqual((unrecorded.quantity, unrecorded.condition), (False, False))

    def test_listing_the_trip_samples_again_changes_nothing(self):
        record = reference_as(self.env[MODEL_HANDOVER_RECORD], "sol_demo.demo_handover_record_collecting")
        lines = record.sample_ids

        self.env[MODEL_HANDOVER_RECORD]._seed_trip_record_demo()

        self.assertEqual(record.sample_ids, lines)
