from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo import demo_report_templates
from odoo.addons.sol_demo.demo_report_templates import prepare_report, report_templates_seeded


@tagged("post_install", "-at_install")
class TestDemoReports(TransactionCase):
    def test_a_demo_report_prints_its_pdf_once_its_number_is_reserved(self):
        if not report_templates_seeded(self.env):
            self.skipTest("The demo report templates need the laboratory files bucket.")
        report = self.env.ref("sol_demo.demo_test_report_draft")
        report.sudo().code = False
        printed = []
        original = demo_report_templates._report_pdf

        def report_pdf(env, record):
            printed.append(record.code)
            return original(env, record)

        with patch.object(demo_report_templates, "_report_pdf", side_effect=report_pdf):
            candidate = prepare_report(self.env, report)

        self.assertTrue(report.code)
        self.assertEqual(printed, [report.code])
        self.assertEqual(candidate.report_number, report.code)
