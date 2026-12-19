from lxml import etree
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import Form, new_test_user, tagged
from odoo.tests.form import O2MProxy
from odoo.tools import mute_logger

from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, make_ready, sign_shown
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_EXPECTED_SAMPLING,
    MODEL_HANDOVER_RECORD,
    MODEL_IR_UI_VIEW,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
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
            self.record.sample_ids.write({"packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id})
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

    def test_extra_samples_add_no_test_and_stay_with_the_sample(self):
        self.expect(1)
        tests = self.sample.test_ids
        self.record.sample_ids.actual_count = 2

        sign_shown(self.record, b"signature-bytes")

        self.assertEqual(self.record.sample_ids.extra_count, 1)
        self.assertEqual(self.sample.test_ids, tests)
        self.assertTrue(self.sample._extras_kept())
        self.assertEqual(self.sample.returnable, "extras")

    def test_a_sample_with_nothing_expected_records_no_difference(self):
        line = self.record.sample_ids

        self.assertEqual((line.expected_count, line.actual_count), (0, 1))
        line.actual_count = 2
        self.assertEqual((line.extra_count, line.missing_count), (0, 0))
        sign_shown(self.record, b"signature-bytes")
        self.assertFalse(self.sample.returnable)

    def test_a_group_without_a_sampling_requirement_expects_no_sample(self):
        self.env[MODEL_EXPECTED_SAMPLING].create({"sample_id": self.sample.id, "group_number": 0})

        self.assertEqual(self.record.sample_ids.expected_count, 0)

    def test_the_differences_of_a_sample_with_nothing_expected_are_shown_empty(self):
        for view in ("view_medilab_handover_record_form", "view_medilab_sample_form"):
            with self.subTest(view=view):
                source = reference_as(self.env[MODEL_IR_UI_VIEW], f"sol_laboratory.{view}").arch
                if not source:
                    self.fail(f"{view} has no arch")
                arch = etree.fromstring(source)
                for name in ("extra_count", "missing_count"):
                    (field,) = arch.iterfind(f".//field//field[@name='{name}']")
                    self.assertEqual(field.get("invisible"), "not expected_count")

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
                        {
                            "sample_id": self.sample.id,
                            "actual_count": 1,
                            "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id,
                            "condition": "good",
                        }
                    )
                ],
            }
        )
        sign_shown(later.with_env(self.record.env), b"signature-bytes")
        self.assertEqual(self.sample.handover_line_ids.mapped("actual_count"), [1, 1])
        # The later record expects only what the first one lacked, so it hands over nothing short.
        self.assertEqual(self.sample.handover_line_ids.mapped("expected_count"), [2, 1])
        self.assertEqual(self.sample.handover_line_ids.mapped("missing_count"), [1, 0])
        self.assertEqual(self.sample.missing_count, 0)

    def short_and_received(self):
        """Hand over one of the sample's two expected samples on the signed record, then receive the sample."""
        self.expect(2)
        self.record.sample_ids.actual_count = 1
        sign_shown(self.record, b"signature-bytes")
        self.sample.with_env(self.record.env).action_receive(
            1, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )

    def new_record_form(self):
        form = Form(self.env[MODEL_HANDOVER_RECORD])
        form.request_id = self.request
        form.handed_over_by_name = "Tran Van Khach"
        form.received_by_id = self.record.received_by_id
        return form

    def test_a_received_sample_handed_over_short_is_listed_on_a_new_record(self):
        self.short_and_received()

        self.assertEqual(self.sample.status, "received")
        self.assertEqual(self.sample.missing_count, 1)
        form = self.new_record_form()
        self.assertEqual(len(form.sample_ids), 1)
        with assert_instance(form.sample_ids, O2MProxy).edit(0) as line:
            self.assertEqual(line.sample_id, self.sample)
            self.assertEqual((line.expected_count, line.actual_count, line.missing_count), (1, 1, 0))
            line.packaging_type_id = self.env.ref("sol_laboratory.packaging_type_bottle")
            line.physical_state = "liquid"
            line.condition = "good"

    def test_handing_over_the_rest_settles_the_shortfall(self):
        self.short_and_received()
        form = self.new_record_form()
        with assert_instance(form.sample_ids, O2MProxy).edit(0) as line:
            line.packaging_type_id = self.env.ref("sol_laboratory.packaging_type_bottle")
            line.physical_state = "liquid"
            line.condition = "good"
        later = form.save()

        sign_shown(later.with_env(self.record.env), b"signature-bytes")

        self.assertEqual(later.sample_ids.missing_count, 0)
        self.assertEqual(self.sample.missing_count, 0)
        self.assertEqual(self.sample.status, "received")
        self.assertEqual(len(self.new_record_form().sample_ids), 0)

    def test_a_line_added_by_hand_expects_what_its_sample_still_lacks(self):
        self.short_and_received()
        form = self.new_record_form()
        assert_instance(form.sample_ids, O2MProxy).remove(0)

        with assert_instance(form.sample_ids, O2MProxy).new() as line:
            self.assertEqual(line.expected_count, 0)
            line.sample_id = self.sample
            line.packaging_type_id = self.env.ref("sol_laboratory.packaging_type_bottle")
            line.physical_state = "liquid"
            line.condition = "good"
            self.assertEqual(line.expected_count, 1)

    def test_a_draft_short_line_counts_nothing_missing_until_signed(self):
        self.expect(2)
        self.record.sample_ids.actual_count = 1

        self.assertEqual(self.record.sample_ids.missing_count, 1)
        self.assertEqual(self.sample.missing_count, 0)

    def test_a_finished_sample_has_nothing_missing(self):
        self.short_and_received()

        self.sample._cancel()

        self.assertEqual(self.sample.missing_count, 0)
        self.assertEqual(len(self.new_record_form().sample_ids), 0)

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
            line.packaging_type_id = self.env.ref("sol_laboratory.packaging_type_bottle")
            line.physical_state = "liquid"
            line.condition = "good"

    def test_a_record_started_by_hand_whose_samples_another_draft_lists_is_not_saved(self):
        form = self.new_record_form()
        self.assertEqual(len(form.sample_ids), 0)

        with self.assertRaises(UserError) as refusal:
            form.save()

        self.assertIn(self.record.code, refusal.exception.args[0])

        self.assertEqual(self.env[MODEL_HANDOVER_RECORD].search([("request_id", "=", self.request.id)]), self.record)

    def test_a_draft_keeps_at_least_one_sample(self):
        with self.assertRaises(UserError):
            self.record.write({"sample_ids": [Command.delete(persisted_id(self.record.sample_ids))]})

        self.assertTrue(self.record.sample_ids)

    def test_the_files_of_a_signed_record_cannot_be_replaced_or_deleted(self):
        sign_shown(self.record, b"signature-bytes")

        record = self.record
        for attachment in record.attachment_id | record.signature_attachment_id | record.staff_signature_attachment_id:
            with self.subTest(attachment=attachment.name):
                with self.assertRaises(UserError):
                    attachment.with_user(self.editor).write({"raw": b"forged"})
                with self.assertRaises(UserError):
                    attachment.with_user(self.editor).unlink()

    def test_the_form_shows_the_records_files_without_opening_them(self):
        view = self.env[MODEL_HANDOVER_RECORD].with_user(self.editor).get_view(view_type="form")
        arch = etree.fromstring(view["arch"])
        shown = {field.get("name"): field for field in arch.iter("field")}

        self.assertIn("'no_open': True", shown["attachment_id"].get("options") or "")
        for name in ("signature_image", "staff_signature_image"):
            self.assertEqual(shown[name].get("widget"), "image")
        self.assertNotIn("signature_attachment_id", shown)
        self.assertNotIn("staff_signature_attachment_id", shown)
        download = arch.find("header/button[@name='action_download']")
        assert download is not None
        # Downloading changes nothing, so it stays offered while someone else edits the record.
        self.assertEqual(download.get("invisible"), "not attachment_id")

    def test_a_signed_record_downloads_its_pdf(self):
        sign_shown(self.record, b"signature-bytes")

        action = self.record.with_user(self.editor).action_download()

        self.assertEqual(action["type"], "ir.actions.act_url")
        self.assertEqual(action["url"], f"/web/content/{self.record.attachment_id.id}?download=true")

    def test_the_form_shows_both_signatures_as_images(self):
        record = self.record.with_user(self.editor)
        self.assertFalse(record.signature_image)
        self.assertFalse(record.staff_signature_image)

        sign_shown(self.record, SIGNATURE_PNG)
        record.invalidate_recordset()

        self.assertEqual(bytes(record.signature_image), SIGNATURE_PNG)
        staff_image = bytes(self.record.received_by_id._signing_image().raw)
        self.assertEqual(bytes(record.staff_signature_image), staff_image)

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
