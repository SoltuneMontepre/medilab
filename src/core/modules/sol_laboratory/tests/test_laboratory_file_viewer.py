import json
import os
from unittest.mock import patch

import jwt
from lxml import html

from odoo.tests import HttpCase, tagged

from .editing_service import SECRET, use_editing_service
from .laboratory_editing_case import LaboratoryEditingCase
from .laboratory_files_case import PASSWORD
from odoo.addons.sol_laboratory.constants.laboratory_bucket import PUBLIC_ADDRESS_VARIABLE
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY, MODEL_LABORATORY_FILE
from odoo.addons.sol_laboratory.services import laboratory_bucket
from odoo.addons.sol_laboratory.services.laboratory_editor_page import CALLBACK_ORIGIN_VARIABLE
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

ADDRESS = "https://bucket.lab.example/version"


@tagged("post_install", "-at_install")
class TestLaboratoryFileViewer(HttpCase, LaboratoryEditingCase):
    """A person who may read a Word, Excel, PowerPoint or PDF file opens its current version read-only in ONLYOFFICE's
    viewer; without ONLYOFFICE the browser takes the version from its presigned address."""

    def setUp(self):
        super().setUp()
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    CALLBACK_ORIGIN_VARIABLE: "https://odoo.lab.example",
                    PUBLIC_ADDRESS_VARIABLE: "https://bucket.lab.example",
                },
            )
        )
        self.enterContext(patch.object(laboratory_bucket, "read_address", return_value=ADDRESS))
        self.authenticate(self.member.login, PASSWORD)

    def view(self, file):
        return self.url_open(f"/medilab/laboratory-files/{file.id}/view", allow_redirects=False)

    def config_of(self, response):
        self.assertEqual(response.status_code, 200, response.text[:200])
        page = assert_instance(html.fromstring(response.content), html.HtmlElement)
        editor = assert_instance(page.get_element_by_id("laboratory-editor"), html.HtmlElement)
        return json.loads(assert_instance(editor.get("data-editor-config"), str))

    def downloads(self, file):
        domain = [
            ("document_model", "=", MODEL_LABORATORY_FILE),
            ("document_id", "=", file.id),
            ("action", "=", "download"),
        ]
        return self.env[MODEL_AUDIT_ENTRY].sudo().search_count(domain)

    def test_a_member_opens_a_spreadsheet_read_only_in_the_viewer(self):
        config = self.config_of(self.view(self.file))

        self.assertEqual(config["documentType"], "cell")
        self.assertEqual(config["document"]["fileType"], "xlsx")
        self.assertEqual(config["document"]["title"], "Kết quả HPLC tháng 10.xlsx")
        self.assertEqual(config["document"]["url"], ADDRESS)
        self.assertEqual(config["document"]["permissions"], {"edit": False, "download": False, "comment": False})
        self.assertEqual(config["editorConfig"]["mode"], "view")
        self.assertNotIn("callbackUrl", config["editorConfig"])
        signed = jwt.decode(config["token"], SECRET, algorithms=["HS256"])
        self.assertEqual(signed["document"]["key"], self.first.sha256)
        self.assertFalse(self.file.editing_session_ids)
        self.assertEqual(self.downloads(self.file), 1)

    def test_word_and_pdf_files_open_in_the_viewer_of_their_type(self):
        for path, document_type in (("2026/Biên bản.DOCX", "word"), ("2026/Sắc ký đồ.pdf", "pdf")):
            with self.subTest(path=path):
                file = self.file_of(path)
                self.save(file, path)

                config = self.config_of(self.view(file))

                self.assertEqual(config["documentType"], document_type)
                self.assertEqual(config["document"]["fileType"], path.rsplit(".", 1)[1].lower())

    def test_without_onlyoffice_the_browser_takes_the_version_from_its_address(self):
        use_editing_service(self, up=False)

        response = self.view(self.file)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], ADDRESS)
        self.assertEqual(self.downloads(self.file), 1)

    def test_a_file_the_viewer_does_not_show_is_not_found(self):
        unsaved = self.file_of("2026/Mới.xlsx")
        data = self.file_of("2026/run-01.csv")
        self.save(data, "mau,Pb\n1,2\n")

        for file in (unsaved, data):
            with self.subTest(path=file.path):
                self.assertEqual(self.view(file).status_code, 404)

    def test_nobody_who_may_not_read_the_file_opens_it(self):
        for user in (self.outsider, self.colleague):
            with self.subTest(user=user.login):
                self.authenticate(user.login, PASSWORD)

                self.assertEqual(self.view(self.file).status_code, 404)
        self.assertEqual(self.downloads(self.file), 0)
