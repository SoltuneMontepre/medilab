import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import jwt
from lxml import html

from odoo.tests import HttpCase, tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.xml_ids import QUOTATION_REPORT
from odoo.addons.sol_laboratory.constants.laboratory_bucket import PUBLIC_ADDRESS_VARIABLE
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_CONTENT
from odoo.addons.sol_laboratory.services.laboratory_editor_page import CALLBACK_ORIGIN_VARIABLE
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.editing_service import SECRET, use_editing_service

STORED = SimpleNamespace(sha256="a" * 64, object_key="quotation-preview")
STORED.sudo = lambda: STORED
READ_ADDRESS = "odoo.addons.sol_laboratory.services.pdf_viewer_page.laboratory_bucket.read_address"


@tagged("post_install", "-at_install")
class TestQuotationPreview(HttpCase, OrderCase):
    """Sales previews the quotation PDF in ONLYOFFICE's viewer instead of downloading it."""

    def setUp(self):
        super().setUp()
        self.order = self.make_quotable_order()
        self.report = self.env.ref(QUOTATION_REPORT)
        self.sales.password = self.sales.login
        self.authenticate(self.sales.login, self.sales.login)

    def preview(self):
        return self.url_open(f"/medilab/pdf-viewer/reports/{self.report.id}/{self.order.id}", allow_redirects=False)

    def test_the_quotation_opens_read_only_in_the_viewer(self):
        use_editing_service(self)
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    CALLBACK_ORIGIN_VARIABLE: "https://odoo.lab.example",
                    PUBLIC_ADDRESS_VARIABLE: "https://bucket.lab.example",
                },
            )
        )
        self.enterContext(patch.object(type(self.env[MODEL_LABORATORY_CONTENT]), "_store_bytes", return_value=STORED))
        self.enterContext(patch(READ_ADDRESS, return_value="https://bucket.lab.example/quotation-preview"))

        response = self.preview()

        self.assertEqual(response.status_code, 200, response.text[:200])
        page = assert_instance(html.fromstring(response.content), html.HtmlElement)
        editor = assert_instance(page.get_element_by_id("laboratory-editor"), html.HtmlElement)
        config = json.loads(assert_instance(editor.get("data-editor-config"), str))
        self.assertEqual(config["documentType"], "pdf")
        self.assertEqual(config["editorConfig"]["mode"], "view")
        self.assertNotIn("callbackUrl", config["editorConfig"])
        self.assertEqual(config["document"]["url"], "https://bucket.lab.example/quotation-preview")
        self.assertFalse(config["document"]["permissions"]["edit"])
        self.assertTrue(config["document"]["title"].endswith(".pdf"))
        self.assertEqual(jwt.decode(config["token"], SECRET, algorithms=["HS256"])["document"]["key"], STORED.sha256)

    def test_without_onlyoffice_the_browser_shows_the_quotation(self):
        use_editing_service(self, up=False)

        response = self.preview()

        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith(f"/report/pdf/{self.report.report_name}/{self.order.id}"))

    def test_a_customer_cannot_open_the_viewer(self):
        self.portal.password = self.portal.login
        self.authenticate(self.portal.login, self.portal.login)

        self.assertEqual(self.preview().status_code, 404)
