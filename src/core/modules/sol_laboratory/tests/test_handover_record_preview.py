from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from .assertions import assert_instance
from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, make_ready, signing_code
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD_SIGNING,
    MODEL_PERSON,
    MODEL_SIGNING_CONFIRMATION,
)
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON


@tagged("post_install", "-at_install")
class TestHandoverRecordPreview(RequestCase):
    """Before the customer signs, the draft handover record is shown as the PDF that will be issued; the customer signs
    only what they were shown, and only after reading it to its end on the web's signing screen."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.record = cls.handover_for(cls.sample)

    def test_the_preview_is_the_pdf_of_the_draft_record_with_a_token_of_what_it_prints(self):
        token = self.record._preview_token()

        pdf = self.record._preview_pdf(token)

        # The test server renders the report without wkhtmltopdf; it is the record's printed layout all the same.
        self.assertIn(assert_instance(self.record.code, str).encode(), pdf)
        self.assertEqual(self.record._preview_token(), token)
        self.record.sample_ids.packaging_type_id = self.env.ref("sol_laboratory.packaging_type_jar")
        self.assertNotEqual(self.record._preview_token(), token)
        with self.assertRaisesRegex(UserError, "changed after it was shown"):
            self.record._preview_pdf(token)

    def test_the_customer_signs_only_the_record_they_were_shown(self):
        shown = self.record._preview_token()
        self.record.sample_ids.condition_note = "Seal broken"

        with self.assertRaisesRegex(UserError, "changed after it was shown"):
            self.record.action_sign(SIGNATURE_PNG, shown)
        with self.assertRaisesRegex(UserError, "was not shown"):
            self.record.action_sign(SIGNATURE_PNG, "")
        self.assertEqual(self.record.status, "draft")

        self.record.action_sign(SIGNATURE_PNG, self.record._preview_token())

        self.assertEqual(self.record.status, "signed")
        self.assertTrue(self.record.attachment_id)

    def test_the_preview_asks_for_the_condition_of_samples_listed_without_one(self):
        self.record.sample_ids.condition = False

        with self.assertRaisesRegex(UserError, "Record the condition of the samples"):
            self.record._preview_pdf()

    def test_a_signed_record_is_only_shown(self):
        self.record.action_sign(SIGNATURE_PNG, self.record._preview_token())

        with self.assertRaisesRegex(UserError, "is signed"):
            self.record._preview_pdf()
        with self.assertRaises(UserError):
            self.record.handed_over_by_name = "Someone else"

    def test_the_web_signing_screen_signs_only_once_the_pdf_was_read_to_its_end(self):
        action = self.record.action_open_customer_signing()
        signing = self.record.env[MODEL_HANDOVER_RECORD_SIGNING].browse(action["res_id"])

        self.assertEqual(action["res_model"], MODEL_HANDOVER_RECORD_SIGNING)
        self.assertEqual(signing.preview_token, self.record._preview_token())
        signing.signature = BinaryBytes(SIGNATURE_PNG)
        with self.assertRaisesRegex(UserError, "read the handover record to its end"):
            signing.action_confirm()
        self.assertEqual(self.record.status, "draft")

        signing.read_to_end = True
        signing.action_confirm()

        self.assertEqual(self.record.status, "signed")

    def test_the_web_asks_for_a_signing_code_first_and_only_the_staff_who_took_the_samples(self):
        self.env.ref(ADMINISTRATOR_PERSON).sudo().signing_confirmed_until = False
        other = make_ready(self.env[MODEL_PERSON].create({"name": "Tran Van Binh", "login": "binh.preview"}))

        action = self.record.action_open_customer_signing()

        self.assertEqual(action["res_model"], MODEL_SIGNING_CONFIRMATION)
        with self.assertRaisesRegex(UserError, "who took the samples"):
            self.record.with_user(other.user_id).action_open_customer_signing()

    def test_a_good_signing_code_goes_on_to_the_customers_signing_screen(self):
        self.env.ref(ADMINISTRATOR_PERSON).sudo().signing_confirmed_until = False
        step = self.record.env[MODEL_SIGNING_CONFIRMATION].browse(self.record.action_open_customer_signing()["res_id"])
        step.code = signing_code()

        action = step.action_confirm()

        self.assertEqual(action["res_model"], MODEL_HANDOVER_RECORD_SIGNING)
        signing = self.record.env[MODEL_HANDOVER_RECORD_SIGNING].browse(action["res_id"])
        self.assertEqual(signing.record_id, self.record)
        self.assertEqual(signing.preview_token, self.record._preview_token())
