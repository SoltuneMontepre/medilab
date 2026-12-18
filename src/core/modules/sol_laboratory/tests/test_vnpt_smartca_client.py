import base64
import os
import secrets
from unittest.mock import MagicMock, patch

import requests

from odoo.tests import TransactionCase, tagged

from .signing_case import ACCOUNT, CREDENTIAL
from odoo.addons.auth_totp.models.totp import TIMESTEP, hotp
from odoo.addons.sol_laboratory.services.vnpt_smartca_client import (
    CLIENT_ID,
    CLIENT_SECRET,
    CONFIRMATION_WAIT,
    DEFAULT_URL,
    PASSWORD,
    TOTP_SECRET,
    USER_ID,
    SmartcaTransaction,
    VnptSmartcaError,
    VnptSmartcaExpired,
    VnptSmartcaRejected,
    vnpt_smartca_client,
)

MODULE = "odoo.addons.sol_laboratory.services.vnpt_smartca_client"
REQUESTS_POST = f"{MODULE}.requests.post"
NOW = 1_800_000_000
DIGEST = b"\x02" * 32
SIGNATURE = b"\x01" * 256


def answer(body, status=200):
    response = MagicMock(status_code=status)
    response.json.return_value = body
    return response


def signed(tran_code="tran"):
    return answer(
        {
            "status_code": 200,
            "message": "SUCCESS",
            "data": {
                "transaction_id": tran_code,
                "signatures": [{"doc_id": "doc", "signature_value": base64.b64encode(SIGNATURE).decode()}],
            },
        }
    )


@tagged("post_install", "-at_install")
class TestVnptSmartcaClient(TransactionCase):
    """The client speaks VNPT SmartCA's remote signing API, with the subscriber from the environment."""

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.dict(os.environ, ACCOUNT))
        self.clock = self.startPatcher(patch(f"{MODULE}.time"))
        self.clock.time.return_value = NOW
        self.clock.monotonic.return_value = 0

    def test_signing_waits_for_the_holder_to_confirm_in_the_app_then_returns_the_signature(self):
        with patch(REQUESTS_POST) as post:
            post.side_effect = [
                answer(
                    {
                        "status_code": 200,
                        "message": "sig_wait_for_user_confirm",
                        "data": {"transaction_id": "ours", "tran_code": "tran"},
                    }
                ),
                answer({"status_code": 200, "message": "sig_wait_for_user_confirm", "data": None}),
                signed(),
            ]

            signature = vnpt_smartca_client().sign_hash(CREDENTIAL, DIGEST, "Phiếu kết quả PKQ.2026.0001")

        self.assertEqual(signature, SIGNATURE)
        sign, *statuses = post.call_args_list
        self.assertEqual(sign.args[0], f"{DEFAULT_URL}/v1/signatures/sign")
        body = sign.kwargs["json"]
        self.assertEqual(
            (body["sp_id"], body["sp_password"], body["user_id"], body["serial_number"]),
            (ACCOUNT[CLIENT_ID], ACCOUNT[CLIENT_SECRET], ACCOUNT[USER_ID], CREDENTIAL),
        )
        self.assertEqual(
            body["sign_files"],
            [
                {
                    "data_to_be_signed": DIGEST.hex(),
                    "doc_id": "Phieu ket qua PKQ20260001",
                    "file_type": "pdf",
                    "sign_type": "hash",
                }
            ],
        )
        self.assertTrue(body["transaction_id"])
        self.assertEqual(body["transaction_desc"], "Phiếu kết quả PKQ.2026.0001")
        self.assertEqual(
            [call.args[0] for call in statuses],
            [f"{DEFAULT_URL}/v1/signatures/sign/{body['transaction_id']}/status"] * 2,
        )
        self.clock.sleep.assert_called_once()

    def test_sending_a_signing_returns_its_transaction_without_waiting(self):
        with patch(REQUESTS_POST) as post:
            post.return_value = answer(
                {
                    "status_code": 200,
                    "message": "sig_wait_for_user_confirm",
                    "data": {"transaction_id": "ours", "tran_code": "tran", "expired_in": 300},
                }
            )

            sent = vnpt_smartca_client().send_hash(CREDENTIAL, DIGEST, "PKQ.2026.0001")

        body = post.call_args.kwargs["json"]
        self.assertEqual(post.call_args.args[0], f"{DEFAULT_URL}/v1/signatures/sign")
        self.assertEqual(sent, SmartcaTransaction(body["transaction_id"], "tran", 300))
        self.assertEqual(post.call_count, 1)
        self.clock.sleep.assert_not_called()

    def test_checking_a_signing_once_answers_how_it_stands(self):
        client = vnpt_smartca_client()
        with patch(REQUESTS_POST) as post:
            post.return_value = answer({"status_code": 200, "message": "PENDING", "data": {"signatures": None}})
            self.assertIsNone(client.check_signing("ours"))
            self.assertEqual(post.call_args.args[0], f"{DEFAULT_URL}/v1/signatures/sign/ours/status")

            post.return_value = signed()
            self.assertEqual(client.check_signing("ours"), SIGNATURE)

            post.return_value = answer({"status_code": 200, "message": "REJECTED", "data": {"signatures": None}})
            with self.assertRaises(VnptSmartcaRejected):
                client.check_signing("ours")

            post.return_value = answer({"status_code": 200, "message": "EXPIRED", "data": {"signatures": None}})
            with self.assertRaises(VnptSmartcaExpired):
                client.check_signing("ours")

        self.clock.sleep.assert_not_called()

    def test_a_signing_nobody_confirms_in_time_raises(self):
        self.clock.monotonic.side_effect = [0, CONFIRMATION_WAIT + 1]
        with patch(REQUESTS_POST) as post:
            post.side_effect = [
                answer({"status_code": 200, "message": "sig_wait_for_user_confirm", "data": {"tran_code": "tran"}}),
                answer({"status_code": 4001, "message": "Transaction waiting", "data": None}),
            ]

            with self.assertRaises(VnptSmartcaError):
                vnpt_smartca_client().sign_hash(CREDENTIAL, DIGEST, "PKQ.2026.0001")

    def test_a_signing_that_expired_in_the_app_raises_without_waiting(self):
        with patch(REQUESTS_POST) as post:
            post.side_effect = [
                answer({"status_code": 200, "message": "sig_wait_for_user_confirm", "data": {"tran_code": "tran"}}),
                answer({"status_code": 200, "message": "EXPIRED", "data": {"expired_in": 0, "signatures": None}}),
            ]

            with self.assertRaises(VnptSmartcaError):
                vnpt_smartca_client().sign_hash(CREDENTIAL, DIGEST, "PKQ.2026.0001")

        self.clock.sleep.assert_not_called()

    def test_a_signing_the_holder_refused_in_the_app_raises_at_once(self):
        with patch(REQUESTS_POST) as post:
            post.side_effect = [
                answer({"status_code": 200, "message": "sig_wait_for_user_confirm", "data": {"tran_code": "tran"}}),
                answer({"status_code": 200, "message": "REJECTED", "data": {"signatures": None}}),
            ]

            with self.assertRaises(VnptSmartcaRejected):
                vnpt_smartca_client().sign_hash(
                    CREDENTIAL, DIGEST, "00006.2612/KQ-VTT", "00006.2612/KQ-VTT – Công ty TNHH Nước Uống Sạch"
                )

        self.clock.sleep.assert_not_called()
        self.assertEqual(post.call_count, 2)
        body = post.call_args_list[0].kwargs["json"]
        self.assertEqual(body["transaction_desc"], "00006.2612/KQ-VTT – Công ty TNHH Nước Uống Sạch")
        self.assertEqual(body["sign_files"][0]["doc_id"], "000062612KQ-VTT")

    def test_an_error_answer_carries_the_reason_smartca_gives(self):
        for body, reason in (
            ({"status_code": 404, "message": "no_credential_match_id_0312345678", "data": None}, "no_credential_match"),
            (
                {
                    "title": "One or more validation errors occurred.",
                    "errors": {"serial_number": ["missing_parameter"]},
                },
                "serial_number: missing_parameter",
            ),
        ):
            with self.subTest(reason=reason), patch(REQUESTS_POST, return_value=answer(body, 400)):
                with self.assertRaisesRegex(VnptSmartcaError, reason):
                    vnpt_smartca_client().sign_hash(CREDENTIAL, DIGEST, "PKQ.2026.0001")

    def test_with_the_password_and_totp_key_smartca_signs_without_a_confirmation(self):
        key = secrets.token_bytes(20)
        password = secrets.token_hex(8)
        with patch.dict(os.environ, {PASSWORD: password, TOTP_SECRET: base64.b32encode(key).decode().lower()}):
            with patch(REQUESTS_POST) as post:
                post.side_effect = [
                    answer(
                        {
                            "status_code": 200,
                            "message": "sig_wait_for_user_confirm",
                            "data": {
                                "transaction_id": "ours",
                                "tran_code": "tran",
                                "sad": "activation",
                                "expired_in": 299,
                            },
                        }
                    ),
                    signed(),
                ]

                signature = vnpt_smartca_client().sign_hash(CREDENTIAL, DIGEST, "PKQ.2026.0001")

        self.assertEqual(signature, SIGNATURE)
        sign, confirm = post.call_args_list
        self.assertEqual(sign.args[0], f"{DEFAULT_URL}/v2/signatures/sign")
        self.assertEqual(sign.kwargs["json"]["password"], password)
        self.assertEqual(sign.kwargs["json"]["otp"], str(hotp(key, NOW // TIMESTEP)).zfill(6))
        self.assertEqual(confirm.args[0], f"{DEFAULT_URL}/v2/signatures/confirm")
        self.assertEqual(confirm.kwargs["json"]["sad"], "activation")
        self.assertEqual(confirm.kwargs["json"]["transaction_id"], sign.kwargs["json"]["transaction_id"])
        self.assertNotIn("otp", confirm.kwargs["json"])

    def test_a_totp_key_that_is_not_base32_raises_before_any_call(self):
        with patch.dict(os.environ, {PASSWORD: secrets.token_hex(8), TOTP_SECRET: "not base32!"}):
            with patch(REQUESTS_POST) as post, self.assertRaises(VnptSmartcaError):
                vnpt_smartca_client().sign_hash(CREDENTIAL, DIGEST, "PKQ.2026.0001")

        post.assert_not_called()

    def test_reading_the_certificates_sends_the_subscriber(self):
        with patch(REQUESTS_POST) as post:
            post.return_value = answer(
                {"status_code": 200, "message": "Success", "data": {"user_certificates": [{"serial_number": "1"}]}}
            )

            certificates = vnpt_smartca_client().certificates()

        self.assertEqual(certificates, [{"serial_number": "1"}])
        self.assertEqual(post.call_args.args[0], f"{DEFAULT_URL}/v1/credentials/get_certificate")
        self.assertEqual(post.call_args.kwargs["json"]["user_id"], ACCOUNT[USER_ID])

    def test_a_refusal_or_an_error_answer_raises(self):
        for response in (
            answer({"status_code": 401, "message": "sp_id or sp_password invalid", "data": None}),
            answer({"status_code": 200, "message": "Success", "data": {}}),
            answer(None, 502),
        ):
            with self.subTest(response=response), patch(REQUESTS_POST, return_value=response):
                with self.assertRaises(VnptSmartcaError):
                    vnpt_smartca_client().certificates()

    def test_an_unreachable_service_raises(self):
        with patch(REQUESTS_POST, side_effect=requests.ConnectionError("refused")), self.assertRaises(VnptSmartcaError):
            vnpt_smartca_client().certificates()

    def test_a_missing_variable_refuses_before_any_call(self):
        with patch.dict(os.environ, {USER_ID: ""}), patch(REQUESTS_POST) as post:
            with self.assertRaises(VnptSmartcaError):
                vnpt_smartca_client()

        post.assert_not_called()
