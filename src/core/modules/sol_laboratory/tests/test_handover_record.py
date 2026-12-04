from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import Form, new_test_user, tagged
from odoo.tests.form import O2MProxy
from odoo.tools import mute_logger

from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, make_ready, sign_shown
from odoo.addons.sol_laboratory.constants.models import MODEL_EXPECTED_SAMPLING, MODEL_HANDOVER_RECORD, MODEL_PERSON
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.services.signing_confirmation import SigningConfirmationRequired
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

EDITOR_PERMISSIONS = (
    "handover_record_read_all",
    "handover_record_edit_all",
    "handover_record_sample_read_all",
    "test_request_read_all",
    "sample_read_all",
    "customer_read_all",
)


@tagged("post_install", "-at_install")
class TestHandoverRecord(RequestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer.email = "reception@anphu.example"
        cls.record = cls.handover_for(cls.sample)
        cls.editor = new_test_user(
            cls.env,
            login="handover.editor",
            groups=",".join(
                ["base.group_user", *(f"sol_laboratory.group_permission_{name}" for name in EDITOR_PERMISSIONS)]
            ),
        )

    def test_signing_stores_the_signature_and_emails_the_pdf(self):
        sign_shown(self.record, b"signature-bytes")

        self.assertEqual(self.record.status, "signed")
        self.assertEqual(bytes(self.record.signature_attachment_id.raw), b"signature-bytes")
        self.assertTrue(self.record.signed_at)
        # Signed outside a request and a phone, there is no device to record.
        self.assertFalse(self.record.signed_device_id)
        self.assertFalse(self.record.signed_browser)
        self.assertTrue(self.record.attachment_id.raw)
        mail = self.env["mail.mail"].search([("model", "=", MODEL_HANDOVER_RECORD), ("res_id", "=", self.record.id)])
        self.assertEqual(mail.email_to, "reception@anphu.example")
        self.assertEqual(mail.attachment_ids, self.record.attachment_id)
        self.assertEqual(self.record.sent_at, self.record.signed_at)

    def test_a_signed_record_cannot_be_edited(self):
        sign_shown(self.record, b"signature-bytes")

        with self.assertRaises(UserError):
            self.record.write({"handed_over_by_name": "Someone else"})
        with self.assertRaises(UserError):
            self.record.sample_ids.write({"quantity": "1 bottle"})
        with self.assertRaises(UserError):
            sign_shown(self.record, b"another-signature")

    def test_only_signing_marks_a_record_signed(self):
        record = self.record.with_user(self.editor)

        with self.assertRaises(UserError):
            record.write({"status": "signed"})
        self.assertEqual(record.status, "draft")
        sign_shown(self.record, b"signature-bytes")
        self.assertEqual(record.status, "signed")

    def expect(self, count):
        """The sample's expected sampling: one row for each sampling group, and one expected sample for each."""
        for number in range(1, count + 1):
            self.env[MODEL_EXPECTED_SAMPLING].create(
                {"sample_id": self.sample.id, "group_number": number, "container_type": f"PET bottle {number}"}
            )

    def test_the_record_lists_the_actual_samples_against_the_expected_ones(self):
        self.expect(2)
        line = self.record.sample_ids

        self.assertEqual((line.expected_count, line.actual_count), (2, 2))
        line.actual_count = 3
        self.assertEqual((line.extra_count, line.missing_count), (1, 0))
        line.actual_count = 1
        self.assertEqual((line.extra_count, line.missing_count), (0, 1))
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), self.cr.savepoint():
            line.actual_count = 0
            line.flush_recordset()

    def test_extra_samples_and_excess_material_add_no_test_and_stay_with_the_sample(self):
        self.expect(1)
        tests = self.sample.test_ids
        self.record.sample_ids.write({"actual_count": 2, "excess_material": "300 mL more than required"})

        sign_shown(self.record, b"signature-bytes")

        self.assertEqual(self.record.sample_ids.extra_count, 1)
        self.assertEqual(self.sample.test_ids, tests)
        self.assertTrue(self.sample._extras_kept())
        self.assertEqual(self.sample.returnable, "extras")

    def test_a_sample_handed_over_short_waits_for_another_collection(self):
        self.expect(2)
        self.record.sample_ids.actual_count = 1
        sign_shown(self.record, b"signature-bytes")

        self.assertEqual(self.record.sample_ids.missing_count, 1)
        self.assertEqual(self.sample.status, "expected")
        self.assertFalse(self.sample._extras_kept())
        later = self.env[MODEL_HANDOVER_RECORD].create(
            {
                "request_id": self.request.id,
                "handed_over_by_name": "Tran Van Khach",
                "received_by_id": self.record.received_by_id.id,
                "sample_ids": [
                    Command.create(
                        {"sample_id": self.sample.id, "actual_count": 1, "quantity": "1 bottle", "condition": "good"}
                    )
                ],
            }
        )
        sign_shown(later.with_env(self.record.env), b"signature-bytes")
        self.assertEqual(self.sample.handover_line_ids.mapped("actual_count"), [1, 1])

    def test_choosing_the_request_lists_its_samples_still_to_be_handed_over(self):
        form = Form(self.env[MODEL_HANDOVER_RECORD])
        form.request_id = self.request
        self.assertEqual(len(form.sample_ids), 0)

        self.expect(2)
        self.record.sample_ids.actual_count = 1
        form = Form(self.env[MODEL_HANDOVER_RECORD])
        form.request_id = self.request
        self.assertEqual(len(form.sample_ids), 1)
        with assert_instance(form.sample_ids, O2MProxy).edit(0) as line:
            self.assertEqual(line.sample_id, self.sample)
            line.quantity = "1 bottle"
            line.condition = "good"

    def test_the_files_of_a_signed_record_cannot_be_replaced(self):
        sign_shown(self.record, b"signature-bytes")

        for attachment in self.record.attachment_id | self.record.signature_attachment_id:
            with self.subTest(attachment=attachment.name), self.assertRaises(UserError):
                attachment.with_user(self.editor).write({"raw": b"forged"})

    def test_signing_keeps_the_staff_members_signature_and_prints_both(self):
        sign_shown(self.record, SIGNATURE_PNG)

        staff_image = self.record.sudo().staff_signature_attachment_id
        customer_image = self.record.sudo().signature_attachment_id
        person_image = self.record.received_by_id._signing_image()
        self.assertEqual(bytes(staff_image.raw), bytes(person_image.raw))
        self.assertEqual((staff_image.res_model, staff_image.res_id), (MODEL_HANDOVER_RECORD, self.record.id))
        self.assertNotEqual(staff_image, person_image)
        self.assertEqual(bytes(staff_image.with_user(self.editor).raw), bytes(person_image.raw))
        self.assertEqual(bytes(customer_image.with_user(self.editor).raw), SIGNATURE_PNG)
        outsider = new_test_user(self.env, login="handover.outsider", groups="base.group_user")
        for image in (staff_image, customer_image):
            with self.subTest(attachment=image.name), self.assertRaises(AccessError):
                image.with_user(outsider).check_access("read")

    def test_only_the_staff_member_who_took_the_samples_has_the_customer_sign(self):
        other = make_ready(
            self.env[MODEL_PERSON].create(
                {
                    "name": "Pham Thi Lan",
                    "login": "lan.pham",
                    "permission_ids": [
                        Command.set(
                            [
                                persisted_id(self.env.ref(f"sol_laboratory.permission_{code}"))
                                for code in (
                                    "handover_record_read_all",
                                    "handover_record_edit_all",
                                    "handover_record_sample_read_all",
                                )
                            ]
                        )
                    ],
                }
            )
        )

        with self.assertRaisesRegex(UserError, "who took the samples"):
            sign_shown(self.record.with_user(other.user_id), b"signature-bytes")
        self.assertEqual(self.record.status, "draft")

    def test_the_customer_signs_only_within_the_staff_members_signing_window(self):
        self.record.received_by_id.sudo().signing_confirmed_until = False

        with self.assertRaises(SigningConfirmationRequired):
            sign_shown(self.record, b"signature-bytes")
        self.assertEqual(self.record.status, "draft")

    def test_a_staff_member_without_a_signature_image_cannot_have_the_customer_sign(self):
        self.record.received_by_id._signing_remove_image()

        with self.assertRaisesRegex(UserError, "My Signature"):
            sign_shown(self.record, b"signature-bytes")
