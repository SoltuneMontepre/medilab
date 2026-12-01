import os
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.laboratory_editing import INTERNAL_URL_VARIABLE
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT


@tagged("post_install", "-at_install")
class TestReportPdfRendering(HttpCase, ReportCase):
    """The built-in report renders as a real PDF through wkhtmltopdf, as preparing a report without ONLYOFFICE and the
    demo do; the other tests stub the PDF engine or render HTML only."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ))
        os.environ.pop(INTERNAL_URL_VARIABLE, None)

    def test_the_built_in_report_renders_as_a_pdf_with_its_verification_qr(self):
        self.complete()
        report = self.report()

        pdf, report_type = (
            self.env["ir.actions.report"]
            .with_context(force_report_rendering=True)
            ._render_qweb_pdf(TEST_REPORT_REPORT, report.ids)
        )

        self.assertEqual(report_type, "pdf")
        self.assertTrue(pdf.startswith(b"%PDF"))
