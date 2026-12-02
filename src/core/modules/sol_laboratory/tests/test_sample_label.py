import re

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import format_date

from .request_case import RequestCase
from .signing_ready import sign_shown
from odoo.addons.sol_laboratory.constants.xml_ids import HANDOVER_RECORD_REPORT, SAMPLE_LABEL_REPORT


@tagged("post_install", "-at_install")
class TestSampleLabel(RequestCase):
    def received(self, samples):
        """The samples, received into the central store, which a label needs."""
        samples.write({"status": "received", "received_at": fields.Datetime.now()})
        return samples

    def test_label_shows_codes_due_date_and_qr_code_but_not_the_customer(self):
        sign_shown(self.handover_for(self.sample), b"signature-bytes")
        self.received(self.sample)
        html = self.env["ir.actions.report"]._render_qweb_html(SAMPLE_LABEL_REPORT, self.sample.ids)[0].decode()
        due_date = self.sample.test_ids.due_date

        self.assertIn(self.sample.code, html)
        self.assertIn(self.request.code, html)
        self.assertIn(format_date(self.env, due_date), html)
        self.assertIn(f'alt="Barcode {self.sample.code}"', html)
        self.assertNotIn(self.customer.name, html)
        self.assertNotIn(self.sample.customer_sample_name, html)

    def test_handover_record_prints_the_letterhead_numbered_samples_and_both_parties(self):
        record = self.handover_for(self.sample)
        sign_shown(record, b"signature-bytes")
        html = self.env["ir.actions.report"]._render_qweb_html(HANDOVER_RECORD_REPORT, record.ids)[0].decode()
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))

        self.assertIn(self.env.company.name, text.split("Handover Record")[0])
        self.assertIn(f"No.: {record.code}", text)
        self.assertIn(f"1 {self.sample.code}", text)
        parties = text.split("Note")[-1]
        self.assertIn("Handed Over By", parties)
        self.assertIn("Tran Van Khach", parties)
        self.assertIn("Received By", parties)
        self.assertIn(record.received_by_id.name, parties)

    def test_printing_waits_for_the_same_samples_signed_handover(self):
        draft = self.handover_for(self.sample)
        other = self.sample.copy({"request_id": self.request.id})
        sign_shown(self.handover_for(other), b"signature-bytes")
        self.received(self.sample | other)

        report = self.env["ir.actions.report"]
        with self.assertRaisesRegex(UserError, "sign the handover"):
            report._render_qweb_html(SAMPLE_LABEL_REPORT, (self.sample | other).ids)
        self.assertEqual(self.request.action_print_labels()["context"]["active_ids"], other.ids)

        sign_shown(draft, b"signature-bytes")
        action = self.request.action_print_labels()
        self.assertEqual(action["report_name"], "sol_laboratory.report_sample_label")
        self.assertCountEqual(action["context"]["active_ids"], (self.sample | other).ids)

    def test_printing_without_a_signed_handover_is_refused(self):
        with self.assertRaisesRegex(UserError, "sign the handover"):
            self.request.action_print_labels()
        self.handover_for(self.sample)
        with self.assertRaisesRegex(UserError, "sign the handover"):
            self.request.action_print_labels()
