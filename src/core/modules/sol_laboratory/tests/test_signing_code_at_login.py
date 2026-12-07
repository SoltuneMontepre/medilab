import base64
import os
import re
from urllib.parse import parse_qs, urlsplit

from odoo import fields
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import phone_person
from .request_case import RequestCase
from .signing_ready import signing_code, wrong_code
from .test_medilab_mobile_handover import STAFF_PERMISSIONS
from odoo.addons.sol_laboratory.constants.approvals import SIGNING_CODE_ATTEMPTS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SIGNING,
    MODEL_SIGNING_CONFIRMATION,
)

STEP = "/web/login/signing"
DESTINATION = "/odoo/handover-records"
# The secret of the staff member's own Odoo two-factor authenticator, apart from their signing authenticator.
ODOO_TOTP_SECRET = base64.b32encode(os.urandom(20)).decode()


@tagged("post_install", "-at_install")
class TestSigningCodeAtLogin(HttpCase, RequestCase):
    """After a web login, a person with a signing authenticator whose browser session has no signing window enters a
    signing code or skips it; nobody else is asked."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = phone_person(cls.env, "Le Thi Lan", "lan.login.code", None, STAFF_PERMISSIONS)
        cls.request.action_confirm()
        cls.record = cls.env[MODEL_HANDOVER_RECORD].create(
            {
                "request_id": cls.request.id,
                "handed_over_at": fields.Datetime.now(),
                "handed_over_by_name": "Tran Van Khach",
                "received_by_id": cls.staff.id,
                "sample_ids": [
                    Command.create(
                        {
                            "sample_id": cls.sample.id,
                            "packaging_type_id": cls.env.ref("sol_laboratory.packaging_type_bottle").id,
                            "condition": "good",
                        }
                    )
                ],
            }
        )

    def form_token(self, page):
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        if token is None:
            self.fail(f"{page.url} has no form token.")
        return token.group(1)

    def log_in(self, login):
        """Log in through the login form on the way to the destination and give where Odoo sends the browser."""
        page = self.url_open("/web/login")
        data = {"login": login, "password": PASSWORD, "csrf_token": self.form_token(page), "redirect": DESTINATION}
        return self.url_open("/web/login", data=data, allow_redirects=False).headers["Location"]

    def send(self, location, **data):
        """Post the signing code step at the location and give where it sends the browser, or the page it shows."""
        page = self.url_open(location)
        self.assertIn("Signing Code", page.text)
        response = self.url_open(page.url, data={**data, "csrf_token": self.form_token(page)}, allow_redirects=False)
        return response.headers.get("Location") or response

    def assert_step(self, location):
        self.assertEqual(urlsplit(location).path, STEP)
        self.assertEqual(parse_qs(urlsplit(location).query)["redirect"], [DESTINATION])

    def open_customer_signing(self):
        method = "action_open_customer_signing"
        return self.make_jsonrpc_request(
            f"/web/dataset/call_kw/{MODEL_HANDOVER_RECORD}/{method}",
            {"model": MODEL_HANDOVER_RECORD, "method": method, "args": [[self.record.id]], "kwargs": {}},
        )

    def code_entries(self):
        return self.env[MODEL_AUDIT_ENTRY].search(
            [
                ("document_model", "=", self.staff._name),
                ("document_id", "=", self.staff.id),
                ("action", "=", "signing_code"),
            ],
            order="id",
        )

    def test_a_good_code_opens_the_window_and_continues_to_the_destination(self):
        step = self.log_in("lan.login.code")
        self.assert_step(step)

        self.assertEqual(urlsplit(self.send(step, code=signing_code())).path, DESTINATION)

        self.assertEqual(self.code_entries().mapped("note"), ["Good signing code"])
        self.assertEqual(self.open_customer_signing()["res_model"], MODEL_HANDOVER_RECORD_SIGNING)

    def test_skipping_continues_and_the_first_signature_asks_for_the_code(self):
        step = self.log_in("lan.login.code")

        self.assertEqual(urlsplit(self.send(step, skip="1")).path, DESTINATION)

        self.assertFalse(self.code_entries())
        self.assertEqual(self.open_customer_signing()["res_model"], MODEL_SIGNING_CONFIRMATION)

    def test_a_wrong_code_stays_on_the_step_and_counts_toward_the_refusal(self):
        step = self.log_in("lan.login.code")

        page = self.send(step, code=wrong_code())

        self.assertEqual(page.status_code, 200)
        self.assertIn("The code is wrong or expired.", page.text)
        self.assertEqual(self.staff.sudo().signing_code_failures, 1)
        self.assertEqual(self.code_entries().mapped("note"), ["Wrong signing code"])

    def test_while_codes_are_refused_the_step_says_so_and_skipping_still_continues(self):
        step = self.log_in("lan.login.code")
        for _attempt in range(SIGNING_CODE_ATTEMPTS):
            self.send(step, code=wrong_code())

        self.assertIn("Too many wrong codes.", self.url_open(step).text)
        self.assertIn("Too many wrong codes.", self.send(step, code=signing_code()).text)
        self.assertEqual(urlsplit(self.send(step, skip="1")).path, DESTINATION)
        self.assertEqual(self.open_customer_signing()["res_model"], MODEL_SIGNING_CONFIRMATION)

    def test_the_step_is_not_asked_again_while_the_session_window_is_open(self):
        self.send(self.log_in("lan.login.code"), code=signing_code())

        self.assertEqual(self.log_in("lan.login.code"), DESTINATION)
        self.assertEqual(self.url_open(STEP, allow_redirects=False).headers["Location"].rstrip("/"), "/odoo")

    def test_odoo_two_factor_comes_first_then_the_signing_code(self):
        self.staff.user_id.sudo().totp_secret = ODOO_TOTP_SECRET
        totp = self.log_in("lan.login.code")
        self.assertEqual(urlsplit(totp).path, "/web/login/totp")
        page = self.url_open(totp)

        response = self.url_open(
            page.url,
            data={"totp_token": signing_code(ODOO_TOTP_SECRET), "csrf_token": self.form_token(page)},
            allow_redirects=False,
        )

        self.assert_step(response.headers["Location"])

    def test_people_without_a_signing_authenticator_and_customers_go_straight_in(self):
        self.staff.sudo().signing_totp_secret = False
        new_test_user(self.env, "login.customer", password=PASSWORD, groups="base.group_portal")
        new_test_user(self.env, "login.employee", password=PASSWORD, groups="base.group_user")

        for login in ("lan.login.code", "login.customer", "login.employee"):
            with self.subTest(login=login):
                self.assertEqual(self.log_in(login), DESTINATION)
