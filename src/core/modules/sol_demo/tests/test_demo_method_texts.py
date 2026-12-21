import hashlib
import io
import os
from pathlib import Path
from unittest.mock import patch

from botocore.exceptions import ClientError, EndpointConnectionError
from lxml import etree
from reportlab.pdfgen import canvas

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_demo import demo_method_texts
from odoo.addons.sol_demo.demo_method_texts import PREFIX, seed_method_texts
from odoo.addons.sol_laboratory.constants.models import MODEL_ACCREDITATION_CERTIFICATE, MODEL_TESTING_METHOD
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

LOGGER = "odoo.addons.sol_demo.demo_method_texts"
STORE = {
    "METHOD_TEXTS_ADDRESS": "store.example.test",
    "METHOD_TEXTS_BUCKET": "texts",
    "METHOD_TEXTS_ACCESS_KEY": "test-access-key",
    "METHOD_TEXTS_SECRET_KEY": "test-secret-key",
}
WITHOUT_STORE = {name: "" for name in STORE}


def _pdf(text):
    output = io.BytesIO()
    page = canvas.Canvas(output)
    page.drawString(72, 720, text)
    page.save()
    return output.getvalue()


def _text(filename, data, *methods):
    return {
        "filename": filename,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "methods": list(methods),
    }


class FakeStore:
    """A store that serves the given objects and answers NoSuchKey for any other."""

    def __init__(self, objects):
        self.objects = objects
        self.requests = []

    def get_object(self, Bucket, Key):
        self.requests.append((Bucket, Key))
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.objects[Key])}


class UnreachableStore:
    def __init__(self):
        self.calls = 0

    def get_object(self, Bucket, Key):
        self.calls += 1
        raise EndpointConnectionError(endpoint_url="https://store.example.test")


@tagged("post_install", "-at_install")
class TestDemoMethodTexts(TransactionCase):
    """The texts of paid standards come from a private store, and only when the database is given its settings."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        methods = cls.env[MODEL_TESTING_METHOD]
        cls.pesticides = reference_as(methods, "sol_demo.demo_testing_method_tcvn_9333")
        cls.metals = reference_as(methods, "sol_demo.demo_testing_method_h157")
        cls.metals_supplements = reference_as(methods, "sol_demo.demo_testing_method_h170")
        (cls.pesticides | cls.metals | cls.metals_supplements).write(
            {"document_file": False, "document_filename": False}
        )

    def test_without_the_store_settings_nothing_is_fetched_or_logged(self):
        with (
            patch.dict(os.environ, WITHOUT_STORE),
            patch.object(demo_method_texts, "store_client") as client,
            self.assertNoLogs(LOGGER),
        ):
            seed_method_texts(self.env)

        client.assert_not_called()
        self.assertTrue(self.pesticides.document_missing)

    def test_with_the_store_each_text_is_attached_to_the_methods_that_lack_it(self):
        pesticides, metals = _pdf("TCVN 9333"), _pdf("TCVN 10912")
        kept = _pdf("Uploaded by the laboratory")
        self.metals_supplements.write({"document_file": BinaryBytes(kept), "document_filename": "own.pdf"})
        store = FakeStore({PREFIX + "pesticides.pdf": pesticides, PREFIX + "metals.pdf": metals})
        texts = [
            _text("pesticides.pdf", pesticides, "demo_testing_method_tcvn_9333"),
            _text("metals.pdf", metals, "demo_testing_method_h157", "demo_testing_method_h170"),
            _text("absent.pdf", _pdf("Not uploaded"), "demo_testing_method_tcvn_8122"),
        ]

        with (
            patch.dict(os.environ, STORE),
            patch.object(demo_method_texts, "method_texts", return_value=texts),
            patch.object(demo_method_texts, "store_client", return_value=store),
            self.assertNoLogs(LOGGER),
        ):
            seed_method_texts(self.env)

        self.assertEqual(self.pesticides.document_file.content, pesticides)
        self.assertEqual(self.pesticides.document_filename, "pesticides.pdf")
        self.assertEqual(self.metals.document_file.content, metals)
        self.assertEqual(self.metals_supplements.document_file.content, kept)
        self.assertEqual(self.metals_supplements.document_filename, "own.pdf")
        self.assertIn(("texts", PREFIX + "absent.pdf"), store.requests)

    def test_a_certificates_document_is_attached_like_a_method_text(self):
        certificates = self.env[MODEL_ACCREDITATION_CERTIFICATE]
        accreditation = reference_as(certificates, "sol_demo.demo_accreditation_certificate_valid")
        accreditation.write({"document_file": False, "document_filename": False})
        scope = _pdf("VILAS 677")
        text = {
            **_text("VILAS-677-scope.pdf", scope),
            "code": "VILAS 677",
            "certificates": ["demo_accreditation_certificate_valid"],
        }
        store = FakeStore({PREFIX + "VILAS-677-scope.pdf": scope})

        with (
            patch.dict(os.environ, STORE),
            patch.object(demo_method_texts, "method_texts", return_value=[text]),
            patch.object(demo_method_texts, "store_client", return_value=store),
            self.assertNoLogs(LOGGER),
        ):
            seed_method_texts(self.env)

        self.assertEqual(accreditation.document_file.content, scope)
        self.assertEqual(accreditation.document_filename, "VILAS-677-scope.pdf")

    def test_a_text_that_differs_from_the_manifest_is_not_attached(self):
        expected = _pdf("TCVN 9333")
        store = FakeStore({PREFIX + "pesticides.pdf": _pdf("Something else")})

        with (
            patch.dict(os.environ, STORE),
            patch.object(
                demo_method_texts,
                "method_texts",
                return_value=[_text("pesticides.pdf", expected, "demo_testing_method_tcvn_9333")],
            ),
            patch.object(demo_method_texts, "store_client", return_value=store),
            self.assertLogs(LOGGER, "WARNING"),
        ):
            seed_method_texts(self.env)

        self.assertTrue(self.pesticides.document_missing)

    def test_an_unreachable_store_logs_once_and_leaves_the_methods_empty(self):
        store = UnreachableStore()
        texts = [
            _text("pesticides.pdf", _pdf("TCVN 9333"), "demo_testing_method_tcvn_9333"),
            _text("metals.pdf", _pdf("TCVN 10912"), "demo_testing_method_h157"),
        ]

        with (
            patch.dict(os.environ, STORE),
            patch.object(demo_method_texts, "method_texts", return_value=texts),
            patch.object(demo_method_texts, "store_client", return_value=store),
            self.assertLogs(LOGGER, "WARNING") as logs,
        ):
            seed_method_texts(self.env)

        self.assertEqual(store.calls, 1)
        self.assertEqual(len(logs.output), 1)
        self.assertTrue(self.pesticides.document_missing)
        self.assertTrue(self.metals.document_missing)

    def test_only_internal_users_can_read_a_method_text(self):
        self.pesticides.write(
            {"document_file": BinaryBytes(_pdf("TCVN 9333")), "document_filename": "TCVN-9333-2012.pdf"}
        )
        attachment = self.env["ir.attachment"].search(
            [
                ("res_model", "=", self.pesticides._name),
                ("res_id", "=", self.pesticides.id),
                ("res_field", "=", "document_file"),
            ]
        )
        portal = new_test_user(self.env, "method.text.portal", groups="base.group_portal")
        public = self.env.ref("base.public_user")

        self.assertTrue(attachment)
        for user in (portal, public):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError):
                    self.pesticides.with_user(user).read(["document_file"])
                with self.assertRaises(AccessError):
                    attachment.with_user(user).check_access("read")
        employee = new_test_user(self.env, "method.text.employee", groups="base.group_user")
        self.assertEqual(self.pesticides.with_user(employee).document_filename, "TCVN-9333-2012.pdf")

    def test_the_manifest_lists_only_demo_methods_without_a_bundled_text(self):
        xml = etree.parse(Path(__file__).resolve().parents[1] / "data/sol_laboratory/testing_method.xml")
        methods = {record.get("id") for record in xml.iterfind("record")}
        bundled = {
            record.get("id")
            for record in xml.iterfind("record")
            if record.find("field[@name='document_file']") is not None
        }
        texts = demo_method_texts.method_texts()
        listed = [method for text in texts for method in text.get("methods", ())]

        self.assertEqual(len(listed), len(set(listed)))
        # The only copy of ISO 16649-2 found is licensed to a company and stamped not for redistribution.
        self.assertNotIn("demo_testing_method_tcvn_7924_2", listed)
        self.assertLessEqual(set(listed), methods - bundled)
        self.assertEqual(len({text["filename"] for text in texts}), len(texts))
        for text in texts:
            with self.subTest(text=text["filename"]):
                self.assertRegex(text["filename"], r"^[A-Za-z0-9.-]+\.pdf$")
                self.assertRegex(text["sha256"], r"^[0-9a-f]{64}$")

    def test_the_manifest_lists_the_demo_certificates_of_real_organisations_without_a_bundled_file(self):
        xml = etree.parse(Path(__file__).resolve().parents[1] / "data/sol_laboratory/accreditation_certificate.xml")
        unbundled = {
            record.get("id", "")
            for record in xml.iterfind("record")
            if record.find("field[@name='document_file']") is None
        }
        listed = [record for text in demo_method_texts.method_texts() for record in text.get("certificates", ())]

        self.assertEqual(sorted(listed), sorted(unbundled))
