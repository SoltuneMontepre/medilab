import io

from PIL import Image

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

SIGNED = ("signed", "fewer", "excess", "collected", "label_scan", "portions")


@tagged("post_install", "-at_install")
class TestDemoHandoverSignatures(TransactionCase):
    """Each signed demo handover record shows the customer's and the staff member's signatures and downloads its PDF,
    as a record the customer signed does."""

    def test_every_signed_demo_record_shows_both_signatures_and_downloads_its_pdf(self):
        for name in SIGNED:
            record = reference_as(self.env[MODEL_HANDOVER_RECORD], f"sol_demo.demo_handover_record_{name}")
            with self.subTest(record=name):
                self.assertEqual(record.status, "signed")
                width, _height = Image.open(io.BytesIO(record.signature_attachment_id.raw)).size
                self.assertGreater(width, 100)
                self.assertEqual(
                    bytes(record.staff_signature_attachment_id.raw), bytes(record.received_by_id._signing_image().raw)
                )
                self.assertEqual(record.attachment_id.mimetype, "application/pdf")
                self.assertTrue(record.sent_at)
                self.assertEqual(
                    record.action_download()["url"], f"/web/content/{record.attachment_id.id}?download=true"
                )
