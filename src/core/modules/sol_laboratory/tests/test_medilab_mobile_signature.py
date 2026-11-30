import base64
import time

from odoo.tests import tagged

from .mobile_phones import PhoneCalls, phone_person
from .signing_ready import SIGNATURE_PNG, signature_png, signing_code, wrong_code
from odoo.addons.auth_totp.models.totp import TIMESTEP
from odoo.addons.sol_laboratory.constants.approvals import SIGNING_CODE_ATTEMPTS
from odoo.addons.sol_laboratory.constants.medilab_mobile import (
    ACTION_REFUSED,
    CONFIRMATION_REQUIRED,
    INVALID_CODE,
    SIGNATURE_MAX_BYTES,
    TOO_LARGE,
    TOO_MANY_CODES,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_DEVICE


@tagged("post_install", "-at_install")
class TestMedilabMobileSignature(PhoneCalls):
    """A person keeps their signature from Medilab Mobile and enters signing codes there; each phone keeps its own
    signing window."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.person = phone_person(cls.env, "Le Thi Lan", "lan.signature", None, ())

    def image_body(self, image):
        return {"image": base64.b64encode(image).decode()}

    def test_the_phone_reads_the_kept_signature_and_whether_the_window_is_open(self):
        closed = self.answered(self.on_phone(self.person, "GET", "/me/signature"))
        self.answered(self.confirm_signing(self.person))
        opened = self.answered(self.on_phone(self.person, "GET", "/me/signature"))

        self.assertEqual((closed["has_signature"], closed["has_authenticator"]), (True, True))
        self.assertEqual(base64.b64decode(closed["image"]), SIGNATURE_PNG)
        self.assertIsNone(closed["confirmed_until"])
        self.assertTrue(opened["confirmed_until"])

    def test_a_good_code_opens_the_window_of_that_phone_only(self):
        confirmed = self.answered(self.confirm_signing(self.person))

        phone = self.env[MODEL_LABORATORY_DEVICE].search([("client_uid", "=", f"phone-{self.person.id}")])
        self.assertTrue(confirmed["confirmed_until"])
        self.assertTrue(phone.sudo().signing_confirmed_until)
        self.assertFalse(self.person.sudo().signing_confirmed_until)

    def test_a_wrong_code_is_refused_and_counted(self):
        refused = self.confirm_signing(self.person, wrong_code())

        self.assertApiRefused(INVALID_CODE, refused)
        self.assertEqual(self.person.sudo().signing_code_failures, 1)

    def test_too_many_wrong_codes_refuse_codes_for_a_while(self):
        for _attempt in range(SIGNING_CODE_ATTEMPTS - 1):
            self.assertApiRefused(INVALID_CODE, self.confirm_signing(self.person, wrong_code()))

        locked = self.confirm_signing(self.person, wrong_code())
        good_but_locked = self.confirm_signing(self.person)

        self.assertApiRefused(TOO_MANY_CODES, locked)
        self.assertGreater(int(locked.headers["Retry-After"]), 0)
        self.assertApiRefused(TOO_MANY_CODES, good_but_locked)

    def test_keeping_a_new_signature_needs_the_window(self):
        new = signature_png(color=(200, 0, 0, 255))

        refused = self.on_phone(self.person, "PUT", "/me/signature", self.image_body(new))
        self.answered(self.confirm_signing(self.person))
        kept = self.answered(self.on_phone(self.person, "PUT", "/me/signature", self.image_body(new)))

        self.assertApiRefused(CONFIRMATION_REQUIRED, refused)
        self.assertEqual(base64.b64decode(kept["image"]), new)
        self.assertEqual(bytes(self.person._signing_image().raw), new)

    def test_a_signature_is_an_image_of_at_most_one_mib(self):
        self.answered(self.confirm_signing(self.person))

        not_image = self.on_phone(self.person, "PUT", "/me/signature", self.image_body(b"GIF89a not an image"))
        too_large = self.on_phone(
            self.person, "PUT", "/me/signature", self.image_body(SIGNATURE_PNG + b"\0" * SIGNATURE_MAX_BYTES)
        )

        self.assertApiRefused(ACTION_REFUSED, not_image)
        self.assertApiRefused(TOO_LARGE, too_large)
        self.assertEqual(bytes(self.person._signing_image().raw), SIGNATURE_PNG)

    def test_signing_in_again_closes_the_window(self):
        self.answered(self.confirm_signing(self.person))
        phone = self.env[MODEL_LABORATORY_DEVICE].search([("client_uid", "=", f"phone-{self.person.id}")])

        self.signed_in_key(self.person.user_id, f"phone-{self.person.id}", name="Pixel 8", platform="android")

        self.assertFalse(phone.sudo().signing_confirmed_until)

    def test_the_phone_refuses_a_replayed_signing_code(self):
        code = signing_code()
        self.answered(self.confirm_signing(self.person, code))
        second_key = self.signed_in_key(
            self.person.user_id, f"second-phone-{self.person.id}", name="Pixel 9", platform="android"
        )

        replayed = self.api("POST", "/signing-confirmation", {"code": code}, key=second_key)
        next_step = self.api(
            "POST",
            "/signing-confirmation",
            {"code": signing_code(moment=time.time() + TIMESTEP)},
            key=second_key,
        )

        self.assertApiRefused(INVALID_CODE, replayed)
        self.assertTrue(self.answered(next_step)["confirmed_until"])
