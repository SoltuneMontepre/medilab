"""Check the Brevo webhook registration without calling Brevo."""

import contextlib
import io
import json
import os
import secrets
import unittest
import urllib.error
from unittest.mock import patch

import brevo_webhook

URL = "https://lims.example.test/medilab/brevo/webhook"


def keys():
    return {"BREVO_API_KEY": secrets.token_urlsafe(), "BREVO_WEBHOOK_TOKEN": secrets.token_urlsafe()}


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def run(argv, environment, answers=()):
    """Run the script with Brevo answering each request in turn. Returns the status, requests and output."""
    sent = []
    pending = list(answers)

    def urlopen(request, timeout=None):
        sent.append(request)
        answer = pending.pop(0)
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
        status = brevo_webhook.main(argv)
    return status, sent, out.getvalue() + err.getvalue()


class BrevoWebhookTest(unittest.TestCase):
    def test_a_new_webhook_is_created_with_the_bearer_token(self):
        environment = keys()
        status, sent, output = run(["brevo_webhook.py", URL], environment, [{"webhooks": []}, {"id": 7}])

        self.assertEqual(status, 0)
        self.assertEqual(sent[0].get_method(), "GET")
        self.assertEqual(sent[0].get_header("Api-key"), environment["BREVO_API_KEY"])
        created = sent[1]
        self.assertEqual((created.get_method(), created.full_url), ("POST", brevo_webhook.API_URL))
        body = json.loads(created.data)
        self.assertEqual(body["url"], URL)
        self.assertEqual(body["type"], "transactional")
        self.assertEqual(body["events"], brevo_webhook.EVENTS)
        self.assertEqual(body["auth"], {"type": "bearer", "token": environment["BREVO_WEBHOOK_TOKEN"]})
        self.assertIn("created", output)
        self.assertNotIn(environment["BREVO_WEBHOOK_TOKEN"], output)

    def test_the_webhook_of_the_url_is_updated_instead_of_duplicated(self):
        existing = {"webhooks": [{"id": 3, "url": "https://other.example.test/hook"}, {"id": 9, "url": URL}]}
        status, sent, output = run(["brevo_webhook.py", URL], keys(), [existing, {}])

        self.assertEqual(status, 0)
        self.assertEqual(len(sent), 2)
        self.assertEqual((sent[1].get_method(), sent[1].full_url), ("PUT", f"{brevo_webhook.API_URL}/9"))
        self.assertIn("updated", output)

    def test_it_refuses_to_run_without_the_api_key_or_the_token(self):
        for missing in ("BREVO_API_KEY", "BREVO_WEBHOOK_TOKEN"):
            with self.subTest(missing=missing):
                environment = {**keys(), missing: ""}
                status, sent, output = run(["brevo_webhook.py", URL], environment)
                self.assertEqual(status, 1)
                self.assertEqual(sent, [])
                self.assertIn(missing, output)

    def test_a_refused_request_fails_without_printing_the_keys(self):
        environment = keys()
        refused = urllib.error.HTTPError(
            brevo_webhook.API_URL,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"code":"unauthorized","message":"Key not found"}'),
        )
        status, _sent, output = run(["brevo_webhook.py", URL], environment, [refused])

        self.assertEqual(status, 1)
        self.assertIn("Key not found", output)
        for value in environment.values():
            self.assertNotIn(value, output)

    def test_only_an_https_url_is_accepted(self):
        status, sent, _output = run(["brevo_webhook.py", "http://lims.example.test/hook"], keys())

        self.assertEqual(status, 2)
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
