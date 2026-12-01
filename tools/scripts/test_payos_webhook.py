"""Check the PayOS webhook registration without calling PayOS."""

import contextlib
import io
import json
import os
import unittest
import urllib.error
from unittest.mock import patch

import payos_webhook

URL = "https://lims.example.test/payment/payos/webhook"
KEYS = {"PAYOS_CLIENT_ID": "test-client", "PAYOS_API_KEY": "test-key"}


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def run(argv, environment, answer=None):
    sent = []

    def urlopen(request, timeout=None):
        sent.append(request)
        if isinstance(answer, Exception):
            raise answer
        return Response(json.dumps(answer).encode())

    out, err = io.StringIO(), io.StringIO()
    with (
        patch.dict(os.environ, environment, clear=True),
        patch("urllib.request.urlopen", side_effect=urlopen),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
    ):
        status = payos_webhook.main(argv)
    return status, sent, out.getvalue() + err.getvalue()


class PayosWebhookTest(unittest.TestCase):
    def test_the_url_is_sent_with_the_channel_keys(self):
        status, sent, output = run(
            ["payos_webhook.py", URL], KEYS, {"code": "00", "desc": "success"}
        )

        self.assertEqual(status, 0)
        request = sent[0]
        self.assertEqual(request.full_url, payos_webhook.CONFIRM_URL)
        self.assertEqual(json.loads(request.data), {"webhookUrl": URL})
        self.assertEqual(request.get_header("X-client-id"), "test-client")
        self.assertEqual(request.get_header("X-api-key"), "test-key")
        self.assertEqual(request.get_header("User-agent"), payos_webhook.USER_AGENT)
        self.assertIn(URL, output)

    def test_a_refused_url_fails_without_printing_the_keys(self):
        status, _sent, output = run(
            ["payos_webhook.py", URL],
            KEYS,
            {"code": "20", "desc": "Webhook url invalid"},
        )

        self.assertEqual(status, 1)
        self.assertIn("Webhook url invalid", output)
        self.assertNotIn("test-key", output)
        self.assertNotIn("test-client", output)

    def test_an_http_error_reports_the_payos_code(self):
        error = urllib.error.HTTPError(
            payos_webhook.CONFIRM_URL,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"code": "401", "desc": "Missing key"}'),
        )
        status, _sent, output = run(["payos_webhook.py", URL], KEYS, error)

        self.assertEqual(status, 1)
        self.assertIn("401 Missing key", output)

    def test_missing_keys_do_not_call_payos(self):
        status, sent, output = run(["payos_webhook.py", URL], {})

        self.assertEqual(status, 1)
        self.assertFalse(sent)
        self.assertIn("PAYOS_CLIENT_ID, PAYOS_API_KEY", output)

    def test_only_an_https_url_is_registered(self):
        status, sent, _output = run(
            ["payos_webhook.py", "http://lims.example.test/payment/payos/webhook"], KEYS
        )

        self.assertEqual(status, 2)
        self.assertFalse(sent)


if __name__ == "__main__":
    unittest.main()
