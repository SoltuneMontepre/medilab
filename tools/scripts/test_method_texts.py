import hashlib
import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import method_texts

STORE = {
    "METHOD_TEXTS_ADDRESS": "store.example.test",
    "METHOD_TEXTS_BUCKET": "texts",
    "METHOD_TEXTS_ACCESS_KEY": "test-access-key",
    "METHOD_TEXTS_SECRET_KEY": "test-secret-key",
}


class StoreFailure(Exception):
    def __init__(self, code, message=""):
        super().__init__(message)
        self.response = {"Error": {"Code": code}}


class FakeS3:
    def __init__(self, objects=None):
        self.objects = dict(objects or {})
        self.puts = []

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise StoreFailure("404")
        return {"Metadata": {"sha256": hashlib.sha256(self.objects[Key]).hexdigest()}}

    def put_object(self, Bucket, Key, Body, ContentType, Metadata):
        self.puts.append(Key)
        self.objects[Key] = Body

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[Key])}


def _text(name, data):
    return {
        "filename": f"{name}.pdf",
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "source": f"{name}/{name}.pdf",
        "methods": [f"demo_testing_method_{name}"],
    }


class MethodTextsTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.files = {"first": b"%PDF-first", "second": b"%PDF-second"}
        for name, data in self.files.items():
            (self.folder / name).mkdir()
            (self.folder / name / f"{name}.pdf").write_bytes(data)
        manifest = [_text(name, data) for name, data in self.files.items()]
        self.enterContext(patch.object(method_texts, "texts", return_value=manifest))

    def test_settings_name_what_is_missing_without_any_value(self):
        with self.assertRaisesRegex(
            method_texts.StoreError, "METHOD_TEXTS_SECRET_KEY"
        ) as raised:
            method_texts.settings({**STORE, "METHOD_TEXTS_SECRET_KEY": " "})
        self.assertNotIn("test-access-key", str(raised.exception))
        self.assertEqual(
            method_texts.settings(STORE)["address"], "https://store.example.test"
        )

    def test_upload_sends_only_missing_or_changed_texts(self):
        s3 = FakeS3(
            {
                "method-texts/first.pdf": self.files["first"],
                "method-texts/second.pdf": b"older",
            }
        )

        self.assertEqual(method_texts.upload(s3, "texts", self.folder), ["second.pdf"])
        self.assertEqual(s3.objects["method-texts/second.pdf"], self.files["second"])

    def test_upload_refuses_a_file_that_differs_from_the_manifest(self):
        (self.folder / "second" / "second.pdf").write_bytes(b"%PDF-edited")
        s3 = FakeS3()

        with self.assertRaisesRegex(
            method_texts.StoreError, "second/second.pdf differs"
        ):
            method_texts.upload(s3, "texts", self.folder)
        self.assertNotIn("method-texts/second.pdf", s3.objects)

    def test_check_requires_the_store_to_refuse_a_request_without_a_key(self):
        s3 = FakeS3(
            {f"method-texts/{name}.pdf": data for name, data in self.files.items()}
        )
        store = method_texts.settings(STORE)

        def refused(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, None)

        def served(request, timeout):
            return _Response(200)

        self.assertEqual(method_texts.check(s3, store, refused), (2, 403))
        with self.assertRaisesRegex(method_texts.StoreError, "got 200"):
            method_texts.check(s3, store, served)

    def test_attach_seeds_in_a_one_off_container_and_needs_the_settings(self):
        with patch.object(method_texts.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(
                method_texts.main(["method_texts.py", "attach", "demo"], STORE), 0
            )
            with patch("sys.stderr", new_callable=io.StringIO):
                self.assertEqual(
                    method_texts.main(["method_texts.py", "attach"], {}), 1
                )

        run.assert_called_once()
        command = run.call_args.args[0]
        self.assertEqual(
            command[1:],
            [
                "tools/scripts/local_compose.py",
                "run",
                "--rm",
                "-T",
                "odoo",
                "odoo",
                "shell",
                "-d",
                "demo",
                "--log-level=warn",
            ],
        )
        self.assertIn("seed_method_texts(env)", run.call_args.kwargs["input"])

    def test_main_prints_no_address_when_the_store_fails(self):
        def failing(_store):
            raise StoreFailure(
                "AccessDenied", "Could not connect to https://store.example.test"
            )

        with (
            patch.object(method_texts, "client", side_effect=failing),
            patch("sys.stderr", new_callable=io.StringIO) as errors,
        ):
            self.assertEqual(method_texts.main(["method_texts.py", "check"], STORE), 1)
        self.assertNotIn("store.example.test", errors.getvalue())
        self.assertIn("AccessDenied", errors.getvalue())


class _Response:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_details):
        return False


if __name__ == "__main__":
    unittest.main()
