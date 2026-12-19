import base64
import io
import time
from datetime import datetime, timedelta

from PIL import Image

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .result_case import ResultCase
from .signing_ready import SIGNATURE_PNG, SIGNING_SECRET, signature_png, signing_code, wrong_code
from odoo.addons.auth_totp.models.totp import TIMESTEP
from odoo.addons.sol_laboratory.constants.approvals import SIGNING_CODE_ATTEMPTS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_IR_ATTACHMENT,
    MODEL_LABORATORY_DEVICE,
    MODEL_MY_SIGNATURE,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_ROLE,
    MODEL_SIGNATURE,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_WORKFLOW_CONFIRMATION,
)
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_ROLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.signing_confirmation import (
    MAX_SIGNATURE_SIZE,
    SigningConfirmationRequired,
    authenticator_url,
    new_secret,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestStoredSignatures(ResultCase):
    """The tester and the head keep a signature and a signing authenticator; their signing window is closed unless a
    test opens it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.tester | cls.head).sudo().signing_confirmed_until = False

    def open_window(self, person):
        person.sudo().signing_confirmed_until = fields.Datetime.now() + timedelta(minutes=5)

    def rows(self, result):
        return self.env[MODEL_SIGNATURE].search(
            [("document_model", "=", result._name), ("document_id", "=", result.id)], order="id"
        )

    def request_sign(self, result, person):
        return self.as_person(result, person).action_request_sign()

    def confirm(self, action, person, code):
        step = self.env[MODEL_SIGNING_CONFIRMATION].with_user(person.user_id).browse(action["res_id"])
        step.code = code
        return step.action_confirm()

    def entries(self, person):
        return self.env[MODEL_AUDIT_ENTRY].search(
            [("document_model", "=", person._name), ("document_id", "=", person.id), ("action", "=", "signing_code")],
            order="id",
        )

    def test_the_sign_button_asks_for_a_code_and_signs_with_a_good_one(self):
        result = self.enter()

        action = self.request_sign(result, self.tester)

        self.assertEqual(action["res_model"], MODEL_SIGNING_CONFIRMATION)
        self.assertFalse(self.rows(result))
        self.confirm(action, self.tester, signing_code())
        self.assertEqual(self.rows(result).signer_id, self.tester)
        self.assertTrue(self.rows(result).sudo().signature_attachment_id)

    def test_a_good_code_lets_the_person_sign_again_without_a_code_within_the_window(self):
        first, second = self.enter(), self.enter(test=self.add_test())
        self.confirm(self.request_sign(first, self.tester), self.tester, signing_code())

        self.assertFalse(self.request_sign(second, self.tester))

        self.assertEqual(self.rows(second).signer_id, self.tester)

    def test_result_review_shows_the_measurement_and_warning_before_signing(self):
        result = self.enter(value=0.0095)
        as_tester = self.as_person(result, self.tester).with_context(review_signature=True)

        action = as_tester.action_request_sign()
        step = as_tester.env[MODEL_SIGNING_CONFIRMATION].browse(action["res_id"])

        self.assertIn(self.parameter.name, assert_instance(step.review_summary, str))
        self.assertIn("0.0095 mg/g", assert_instance(step.review_summary, str))
        self.assertEqual(step.review_warning, as_tester.check_preview)
        self.assertTrue(step.review_needs_code)
        self.assertEqual(result.status, "none")
        self.confirm(action, self.tester, signing_code())
        self.assertEqual(result.status, "requested")
        self.assertEqual(result.check_warning, step.review_warning)

    def test_result_review_requires_confirmation_with_an_open_signing_window(self):
        result = self.enter()
        self.open_window(self.tester)
        as_tester = self.as_person(result, self.tester).with_context(review_signature=True)

        action = as_tester.action_request_sign()
        step = as_tester.env[MODEL_SIGNING_CONFIRMATION].browse(action["res_id"])

        self.assertFalse(step.review_needs_code)
        self.assertFalse(self.rows(result))
        step.action_confirm()
        self.assertEqual(self.rows(result).signer_id, self.tester)

    def test_result_review_cannot_sign_a_record_changed_after_display(self):
        result = self.enter()
        self.open_window(self.tester)
        as_tester = self.as_person(result, self.tester).with_context(review_signature=True)
        action = as_tester.action_request_sign()
        step = as_tester.env[MODEL_SIGNING_CONFIRMATION].browse(action["res_id"])

        # The Odoo tests share one SQL transaction; move the observed timestamp to simulate a newer request.
        step.reviewed_write_date = str(assert_instance(result.write_date, datetime) - timedelta(seconds=1))
        with self.assertRaisesRegex(UserError, "This record changed"):
            step.action_confirm()
        self.assertFalse(self.rows(result))

    def test_retracting_a_result_shows_the_target_before_returning_it_to_draft(self):
        result = self.enter()
        self.confirm(self.request_sign(result, self.tester), self.tester, signing_code())
        as_tester = self.as_person(result, self.tester).with_context(review_retraction=True)

        action = as_tester.action_withdraw()
        step = as_tester.env[MODEL_WORKFLOW_CONFIRMATION].browse(action["res_id"])

        self.assertIn(self.parameter.name, assert_instance(step.summary, str))
        self.assertIn("returns the result to draft", assert_instance(step.summary, str))
        self.assertEqual(result.status, "requested")
        step.action_confirm()
        self.assertEqual(result.status, "none")

    def test_the_window_lasts_the_hours_of_the_settings(self):
        self.env[MODEL_RES_CONFIG_SETTINGS].create({"signing_confirmation_hours": 3}).execute()
        before = assert_instance(fields.Datetime.now(), datetime)

        self.confirm(self.request_sign(self.enter(), self.tester), self.tester, signing_code())

        until = assert_instance(self.tester.sudo().signing_confirmed_until, datetime)
        self.assertGreaterEqual(until, before + timedelta(hours=3) - timedelta(seconds=1))
        self.assertLessEqual(until, assert_instance(fields.Datetime.now(), datetime) + timedelta(hours=3))

    def test_the_window_lasts_a_working_day_by_default(self):
        self.assertEqual(self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("signing_confirmation_hours"), 12)

    def test_the_window_hours_stay_between_one_and_twenty_four(self):
        for hours in (0, 25):
            with self.subTest(hours=hours), self.assertRaises(ValidationError):
                self.env[MODEL_RES_CONFIG_SETTINGS].create({"signing_confirmation_hours": hours})
        for hours in (1, 24):
            with self.subTest(hours=hours):
                self.env[MODEL_RES_CONFIG_SETTINGS].create({"signing_confirmation_hours": hours})

    def test_an_expired_window_asks_for_a_code_again(self):
        self.tester.sudo().signing_confirmed_until = fields.Datetime.now() - timedelta(seconds=1)

        action = self.request_sign(self.enter(), self.tester)

        self.assertEqual(action["res_model"], MODEL_SIGNING_CONFIRMATION)

    def test_a_wrong_code_signs_nothing_and_shows_why_on_the_step(self):
        result = self.enter()

        action = self.confirm(self.request_sign(result, self.tester), self.tester, wrong_code())

        self.assertEqual(action["res_model"], MODEL_SIGNING_CONFIRMATION)
        step = self.env[MODEL_SIGNING_CONFIRMATION].browse(action["res_id"])
        self.assertTrue(step.error)
        self.assertFalse(step.code)
        self.assertFalse(self.rows(result))
        self.assertEqual(self.tester.sudo().signing_code_failures, 1)
        self.assertEqual(self.entries(self.tester).mapped("note"), ["Wrong signing code"])

    def test_too_many_wrong_codes_refuse_even_a_good_code_for_a_while(self):
        result = self.enter()
        action = self.request_sign(result, self.tester)
        for _attempt in range(SIGNING_CODE_ATTEMPTS):
            action = self.confirm(action, self.tester, wrong_code())

        action = self.confirm(action, self.tester, signing_code())

        error = assert_instance(self.env[MODEL_SIGNING_CONFIRMATION].browse(action["res_id"]).error, str)
        self.assertIn("Too many wrong codes", error)
        self.assertFalse(self.rows(result))
        refused_until = assert_instance(self.tester.sudo().signing_codes_refused_until, datetime)
        self.assertGreater(refused_until, assert_instance(fields.Datetime.now(), datetime))

    def test_a_good_code_resets_the_count_of_wrong_ones(self):
        action = self.request_sign(self.enter(), self.tester)
        action = self.confirm(action, self.tester, wrong_code())

        self.confirm(action, self.tester, signing_code())

        self.assertEqual(self.tester.sudo().signing_code_failures, 0)
        self.assertEqual(self.entries(self.tester).mapped("note"), ["Wrong signing code", "Good signing code"])

    def test_signing_without_a_signature_image_is_refused_before_asking_a_code(self):
        self.tester._signing_remove_image()

        with self.assertRaisesRegex(UserError, "My Signature"):
            self.request_sign(self.enter(), self.tester)

    def test_signing_without_an_authenticator_is_refused_before_asking_a_code(self):
        self.tester.sudo().signing_totp_secret = False

        with self.assertRaisesRegex(UserError, "authenticator"):
            self.request_sign(self.enter(), self.tester)

    def test_a_person_who_may_not_sign_is_refused_before_asking_a_code(self):
        result = self.enter()
        outsider = self.create_person(
            "Le Van Khoa", self.department, "khoa.outsider", permissions=("test_result.read.all",)
        )

        with self.assertRaises(UserError):
            self.request_sign(result, outsider)

    def test_signing_directly_with_a_closed_window_is_refused(self):
        with self.assertRaises(SigningConfirmationRequired):
            self.send(self.enter())

    def test_the_signature_keeps_a_copy_of_the_image_that_outlives_a_new_one(self):
        self.open_window(self.tester)
        result = self.enter()
        self.send(result)
        row = self.rows(result)
        signed = row.sudo().signature_attachment_id

        self.tester.with_user(self.tester.user_id)._signing_set_image(signature_png(color=(200, 0, 0, 255)))

        self.assertEqual(bytes(signed.raw), SIGNATURE_PNG)
        self.assertNotEqual(signed, self.tester._signing_image())
        self.assertEqual((signed.res_model, signed.res_id), (MODEL_SIGNATURE, row.id))

    def test_a_rejection_needs_no_code_and_keeps_no_image(self):
        self.open_window(self.tester)
        result = self.enter()
        self.send(result)

        self.as_person(result, self.head).action_reject("Wrong unit.")

        self.assertEqual(self.rows(result)[-1].decision, "rejected")
        self.assertFalse(self.rows(result)[-1].sudo().signature_attachment_id)

    def test_the_secret_and_the_image_are_hidden_from_everyone(self):
        person = self.tester.with_user(self.tester.user_id)

        for name in (
            "signing_totp_secret",
            "signing_totp_last_counter",
            "signature_attachment_id",
            "signing_confirmed_until",
        ):
            with self.subTest(field=name), self.assertRaises(AccessError):
                person.read([name])
        self.assertTrue(person.has_signature)
        self.assertTrue(person.has_signing_authenticator)
        admin = self.create_person(
            "Le Admin",
            self.department,
            "admin.kept.image",
            roles=reference_as(self.env[MODEL_ROLE], ADMINISTRATOR_ROLE),
        )
        kept = self.tester._signing_image()
        with self.assertRaises(AccessError):
            kept.with_user(admin.user_id).check_access("read")
        self.assertFalse(self.env[MODEL_IR_ATTACHMENT].with_user(admin.user_id).search([("id", "=", kept.id)]))

    def test_confirming_without_a_code_asks_for_one_and_counts_no_wrong_code(self):
        result = self.enter()
        self.tester.sudo().signing_confirmed_until = False

        asked = self.confirm(self.request_sign(result, self.tester), self.tester, False)

        step = self.env[MODEL_SIGNING_CONFIRMATION].browse(asked["res_id"])
        self.assertIn("Enter the code", assert_instance(step.error, str))
        self.assertFalse(self.rows(result))
        self.assertEqual(self.tester.sudo().signing_code_failures, 0)

    def test_a_used_signing_code_cannot_be_replayed(self):
        first = self.enter()
        second = self.enter(test=self.add_test())
        code = signing_code()
        self.confirm(self.request_sign(first, self.tester), self.tester, code)
        self.tester.sudo().signing_confirmed_until = False

        refused = self.confirm(self.request_sign(second, self.tester), self.tester, code)

        step = self.env[MODEL_SIGNING_CONFIRMATION].browse(refused["res_id"])
        self.assertIn("already used", assert_instance(step.error, str))
        self.assertFalse(self.rows(second))
        self.assertEqual(self.tester.sudo().signing_code_failures, 1)
        self.confirm(refused, self.tester, signing_code(moment=time.time() + TIMESTEP))
        self.assertEqual(self.rows(second).signer_id, self.tester)

    def test_signature_image_copies_are_readable_only_by_people_who_read_the_owning_document(self):
        self.open_window(self.tester)
        result = self.enter()
        self.send(result)
        row = self.rows(result)
        image = row.sudo().signature_attachment_id
        signature_reader = self.create_person(
            "Vo Signature", self.department, "vo.signature.only", permissions=("signature.read.all",)
        )
        result_reader = self.create_person(
            "Do Result", self.department, "do.result.reader", permissions=("test_result.read.all",)
        )

        with self.assertRaises(AccessError):
            image.with_user(signature_reader.user_id).check_access("read")
        self.assertFalse(
            self.env[MODEL_IR_ATTACHMENT]
            .with_user(signature_reader.user_id)
            .search([("res_model", "=", MODEL_SIGNATURE), ("id", "=", image.id)])
        )
        self.assertEqual(bytes(image.with_user(result_reader.user_id).raw), SIGNATURE_PNG)
        self.assertEqual(
            self.env[MODEL_IR_ATTACHMENT]
            .with_user(result_reader.user_id)
            .search([("res_model", "=", MODEL_SIGNATURE), ("id", "=", image.id)]),
            image,
        )
        with self.assertRaises(UserError):
            image.with_user(result_reader.user_id).unlink()

    def test_signing_confirmation_refuses_a_model_that_does_not_sign(self):
        step = (
            self.env[MODEL_SIGNING_CONFIRMATION]
            .with_user(self.tester.user_id)
            .create({"document_model": "res.partner", "document_id": self.tester.user_id.partner_id.id})
        )
        step.code = signing_code()

        with self.assertRaisesRegex(UserError, "does not sign"):
            step.action_confirm()

    def test_the_trail_masks_the_secret(self):
        person = self.create_person("Tran Minh", self.department, "minh.trail")
        person.sudo().signing_totp_secret = new_secret()
        secret = person.sudo().signing_totp_secret
        entries = self.env[MODEL_AUDIT_ENTRY].search(
            [("document_model", "=", person._name), ("document_id", "=", person.id)]
        )

        self.assertTrue(entries)
        self.assertNotIn(SIGNING_SECRET, str(entries.read()))
        self.assertNotIn(secret, str(entries.read()))


@tagged("post_install", "-at_install")
class TestMySignature(ResultCase):
    """The tester sets up their signing authenticator and keeps their signature on My Signature."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.password = new_secret()
        cls.newcomer = cls.create_person("Pham Van Dung", cls.department, "dung.newcomer", ready=False)
        (cls.newcomer.user_id | cls.tester.user_id).sudo().write({"password": cls.password})

    def page(self, person):
        return self.env[MODEL_MY_SIGNATURE].with_user(person.user_id).create({})

    def reopened(self, person, action):
        return self.env[MODEL_MY_SIGNATURE].with_user(person.user_id).browse(action["res_id"])

    def set_up(self, person, secret=SIGNING_SECRET):
        page = self.page(person)
        page.write(
            {"authenticator_secret": secret, "authenticator_code": signing_code(secret), "password": self.password}
        )
        return self.reopened(person, page.action_save_authenticator())

    def test_a_newcomer_sets_up_the_authenticator_from_a_qr_code_then_keeps_a_signature(self):
        page = self.reopened(self.newcomer, self.page(self.newcomer).action_start_authenticator())
        self.assertTrue(page.authenticator_qr)
        secret = assert_instance(page.authenticator_secret, str)
        page.authenticator_code = signing_code(secret)
        page.password = self.password

        page = self.reopened(self.newcomer, page.action_save_authenticator())

        self.assertFalse(page.error)
        self.assertTrue(page.has_signing_authenticator)
        page.new_signature = base64.b64encode(SIGNATURE_PNG).decode()
        page = self.reopened(self.newcomer, page.action_save_signature())
        self.assertFalse(page.error)
        self.assertTrue(page.has_signature)
        self.assertTrue(page.current_signature)

    def test_first_authenticator_setup_and_setup_after_reset_need_the_login_password(self):
        secret = new_secret()
        without_password = self.page(self.newcomer)
        without_password.write({"authenticator_secret": secret, "authenticator_code": signing_code(secret)})
        refused = self.reopened(self.newcomer, without_password.action_save_authenticator())
        self.assertIn("password", assert_instance(refused.error, str).lower())
        self.assertFalse(self.newcomer.has_signing_authenticator)

        refused.write(
            {
                "authenticator_secret": secret,
                "authenticator_code": signing_code(secret),
                "password": new_secret(),
            }
        )
        wrong = self.reopened(self.newcomer, refused.action_save_authenticator())
        self.assertIn("password", assert_instance(wrong.error, str).lower())
        self.assertFalse(wrong.password)
        self.assertFalse(self.newcomer.has_signing_authenticator)

        wrong.write(
            {
                "authenticator_secret": secret,
                "authenticator_code": signing_code(secret),
                "password": self.password,
            }
        )
        saved = self.reopened(self.newcomer, wrong.action_save_authenticator())
        self.assertFalse(saved.error)
        self.assertTrue(self.newcomer.has_signing_authenticator)

        self.newcomer.action_reset_signing_authenticator()
        again = new_secret()
        after_reset = self.page(self.newcomer)
        after_reset.write({"authenticator_secret": again, "authenticator_code": signing_code(again)})
        missing_again = self.reopened(self.newcomer, after_reset.action_save_authenticator())
        self.assertIn("password", assert_instance(missing_again.error, str).lower())
        self.assertFalse(self.newcomer.has_signing_authenticator)

    def test_closing_my_signature_removes_an_unfinished_authenticator_secret(self):
        started = self.reopened(self.newcomer, self.page(self.newcomer).action_start_authenticator())
        self.assertTrue(started.authenticator_secret)
        with self.assertRaises(AccessError):
            started.with_user(self.tester.user_id).read(["authenticator_secret"])

        action = started.action_close()

        self.assertEqual(action["type"], "ir.actions.act_window_close")
        self.assertFalse(started.sudo().exists())
        first = self.reopened(self.newcomer, self.page(self.newcomer).action_start_authenticator())
        second = self.page(self.newcomer)
        self.assertFalse(first.sudo().exists())
        self.assertTrue(second.exists())

    def test_a_signature_cannot_be_kept_before_the_authenticator(self):
        page = self.page(self.newcomer)
        page.new_signature = base64.b64encode(SIGNATURE_PNG).decode()

        page = self.reopened(self.newcomer, page.action_save_signature())

        self.assertIn("authenticator", assert_instance(page.error, str))
        self.assertFalse(self.newcomer.has_signature)

    def test_the_authenticator_is_kept_only_with_a_code_of_it(self):
        page = self.page(self.newcomer)
        page.write({"authenticator_secret": new_secret(), "authenticator_code": "123456", "password": self.password})

        page = self.reopened(self.newcomer, page.action_save_authenticator())

        self.assertTrue(page.error)
        self.assertFalse(self.newcomer.has_signing_authenticator)

    def test_changing_the_signature_with_a_closed_window_needs_a_code(self):
        self.tester.sudo().signing_confirmed_until = False
        page = self.page(self.tester)
        page.new_signature = base64.b64encode(signature_png(color=(200, 0, 0, 255))).decode()
        old = self.tester._signing_image()

        refused = self.reopened(self.tester, page.action_save_signature())

        self.assertTrue(refused.error)
        self.assertEqual(self.tester._signing_image(), old)
        refused.write(
            {
                "new_signature": base64.b64encode(signature_png(color=(200, 0, 0, 255))).decode(),
                "code": signing_code(),
            }
        )
        kept = self.reopened(self.tester, refused.action_save_signature())
        self.assertFalse(kept.error)
        self.assertNotEqual(self.tester._signing_image(), old)
        self.assertFalse(old.exists())

    def test_an_uploaded_jpeg_is_kept_as_png(self):
        self.set_up(self.newcomer)
        page = self.page(self.newcomer)
        output = io.BytesIO()
        Image.open(io.BytesIO(SIGNATURE_PNG)).convert("RGB").save(output, format="JPEG")
        page.new_signature = base64.b64encode(output.getvalue()).decode()

        page = self.reopened(self.newcomer, page.action_save_signature())

        self.assertFalse(page.error)
        self.assertEqual(self.newcomer._signing_image().mimetype, "image/png")

    def test_a_file_that_is_not_an_image_is_refused(self):
        self.set_up(self.newcomer)
        page = self.page(self.newcomer)
        page.new_signature = base64.b64encode(b"%PDF-1.4 not a signature").decode()

        page = self.reopened(self.newcomer, page.action_save_signature())

        self.assertTrue(page.error)
        self.assertFalse(self.newcomer.has_signature)

    def test_replacing_the_authenticator_needs_a_code_of_the_old_one(self):
        self.tester.sudo().signing_confirmed_until = False
        phone = self.open_phone_window(self.tester, "pixel-8-replace-test")
        secret = new_secret()
        page = self.page(self.tester)
        page.write({"authenticator_secret": secret, "authenticator_code": signing_code(secret)})

        refused = self.reopened(self.tester, page.action_save_authenticator())

        self.assertTrue(refused.error)
        self.assertEqual(self.tester.sudo().signing_totp_secret, SIGNING_SECRET)
        refused.write(
            {"authenticator_secret": secret, "authenticator_code": signing_code(secret), "code": signing_code()}
        )
        replaced = self.reopened(self.tester, refused.action_save_authenticator())
        self.assertFalse(replaced.error)
        self.assertEqual(self.tester.sudo().signing_totp_secret, secret)
        self.assertFalse(phone.signing_confirmed_until)

    def open_phone_window(self, person, client_uid):
        """A phone of the person with an open signing window."""
        devices = self.env[MODEL_LABORATORY_DEVICE].with_user(person.user_id)
        _key, key_id = devices._new_key("Pixel 8", phone=True)
        return devices.sudo().create(
            {
                "user_id": person.user_id.id,
                "client_uid": client_uid,
                "name": "Pixel 8",
                "platform": "android",
                "api_key_id": key_id,
                "signing_confirmed_until": fields.Datetime.now() + timedelta(minutes=10),
            }
        )

    def test_only_the_person_sets_their_own_signature(self):
        with self.assertRaises(UserError):
            self.tester.with_user(self.head.user_id)._signing_set_image(SIGNATURE_PNG)

    def test_the_authenticator_url_names_medilab_and_the_login(self):
        url = authenticator_url(SIGNING_SECRET, "an.nguyen")

        self.assertTrue(url.startswith("otpauth://totp/MediLab:an.nguyen?"))
        self.assertIn(f"secret={SIGNING_SECRET}", url)
        self.assertIn("issuer=MediLab", url)

    def test_an_administrator_removes_a_signature_and_resets_an_authenticator(self):
        admin = self.create_person(
            "Nguyen Admin", self.department, "admin.reset", roles=reference_as(self.env[MODEL_ROLE], ADMINISTRATOR_ROLE)
        )
        phone = self.open_phone_window(self.tester, "pixel-8-reset-test")
        self.tester.sudo().write(
            {
                "signing_totp_last_counter": 50_000,
                "signing_confirmed_until": fields.Datetime.now() + timedelta(minutes=10),
            }
        )

        self.tester.with_user(admin.user_id).action_remove_signature()
        self.tester.with_user(admin.user_id).action_reset_signing_authenticator()

        self.assertFalse(self.tester.has_signature)
        self.assertFalse(self.tester.has_signing_authenticator)
        self.assertEqual(self.tester.sudo().signing_totp_last_counter, 0)
        self.assertFalse(self.tester.sudo().signing_confirmed_until)
        self.assertFalse(phone.sudo().signing_confirmed_until)
        with self.assertRaises(UserError):
            self.as_person(self.enter(), self.tester).action_request_sign()

    def test_a_person_without_the_right_cannot_remove_another_signature(self):
        editor = self.create_person(
            "Pham Editor", self.department, "pham.person.editor", permissions=("person.read.all", "person.edit.all")
        )
        with self.assertRaises(AccessError):
            self.head.with_user(self.tester.user_id).action_remove_signature()
        with self.assertRaises(AccessError):
            self.head.with_user(editor.user_id).action_remove_signature()
        with self.assertRaises(AccessError):
            self.head.with_user(editor.user_id).action_reset_signing_authenticator()

    def test_signature_image_refuses_too_many_pixels_and_transposes_and_shrinks_photos(self):
        self.set_up(self.newcomer)
        huge = io.BytesIO()
        Image.new("L", (4500, 4000), 255).save(huge, format="PNG", optimize=True)
        page = self.page(self.newcomer)
        page.new_signature = base64.b64encode(huge.getvalue()).decode()
        refused = self.reopened(self.newcomer, page.action_save_signature())
        self.assertIn("pixels", assert_instance(refused.error, str))
        self.assertFalse(self.newcomer.has_signature)

        rotated = Image.new("RGB", (2400, 800), (255, 255, 255))
        exif = rotated.getexif()
        exif[0x0112] = 6
        photo = io.BytesIO()
        rotated.save(photo, format="JPEG", exif=exif.tobytes())
        refused.new_signature = base64.b64encode(photo.getvalue()).decode()
        kept = self.reopened(self.newcomer, refused.action_save_signature())
        self.assertFalse(kept.error)
        with Image.open(io.BytesIO(bytes(self.newcomer._signing_image().raw))) as stored:
            width, height = stored.size
        self.assertLess(width, height)
        self.assertLessEqual(width, MAX_SIGNATURE_SIZE[0])
        self.assertLessEqual(height, MAX_SIGNATURE_SIZE[1])

    def test_my_signature_lets_the_person_set_or_replace_but_not_remove(self):
        page = self.page(self.tester)
        view = page.get_view(view_type="form")

        self.assertFalse(hasattr(page, "action_remove_signature"))
        self.assertNotIn("action_remove_signature", view["arch"])
