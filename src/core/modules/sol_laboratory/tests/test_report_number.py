import os
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .report_case import ReportCase
from .signing_case import patch_report_pdf
from odoo.addons.sol_laboratory.constants.laboratory_editing import INTERNAL_URL_VARIABLE
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

# The sequence the reports are numbered from.
REPORT_SEQUENCE = "sol_laboratory.sequence_test_report"


@tagged("post_install", "-at_install")
class TestReportNumber(ReportCase):
    """A test report is numbered as the letter it goes out under: the count of the year's reservations, the year and
    month of its reservation and the laboratory's document code, such as 00001.2612/KQ-VTT."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ))
        os.environ.pop(INTERNAL_URL_VARIABLE, None)
        patch_report_pdf(self)
        # The demo's reports reserved numbers this year; each test counts from the first reservation of its years.
        self.env.ref(REPORT_SEQUENCE).date_range_ids.unlink()
        self.env.company.tz = "Asia/Ho_Chi_Minh"

    def reserve(self, day):
        return self.env["ir.sequence"].next_by_code(MODEL_TEST_REPORT, sequence_date=fields.Date.to_date(day))

    def test_the_count_starts_again_each_january(self):
        self.assertEqual(
            [self.reserve("2026-12-01"), self.reserve("2026-12-31"), self.reserve("2027-01-02")],
            ["00001.2612/KQ-VTT", "00002.2612/KQ-VTT", "00001.2701/KQ-VTT"],
        )

    def test_the_count_goes_on_through_the_months_of_a_year(self):
        self.assertEqual(
            [self.reserve("2026-11-30"), self.reserve("2026-12-01")], ["00001.2611/KQ-VTT", "00002.2612/KQ-VTT"]
        )

    def test_preparing_reserves_the_number_of_the_laboratorys_day(self):
        self.complete()
        # 01:00 on the first of January in the laboratory, still 2026 in UTC.
        with freeze_time("2026-12-31 18:00:00"):
            self.run_preparation()
        report = self.report()
        self.assertEqual(report.code, "00001.2701/KQ-VTT")
        self.assertEqual(report._candidate().report_number, report.code)
        self.assertEqual(report._candidate().attachment_id.name, "00001.2701-KQ-VTT.pdf")

    def test_preparing_again_keeps_the_reserved_number(self):
        self.complete()
        self.run_preparation()
        report = self.report()
        number = report.code
        self.as_person(report, self.lab_head).action_prepare_pdf()
        self.assertEqual(report.code, number)

    def test_an_abandoned_reservation_is_never_given_again(self):
        self.complete()
        report = self.report().sudo()
        # Another report took the year's first number.
        self.reserve(fields.Date.context_today(report.with_context(tz=self.env.company.tz)))
        printing = type(self.env["ir.actions.report"])
        with (
            self.assertRaises(UserError),
            self.env.cr.savepoint(),
            patch.object(printing, "_render_qweb_pdf", side_effect=UserError("The PDF engine is down.")),
        ):
            report._prepare_pdf()
        self.env.invalidate_all()
        self.assertFalse(report.code)

        report._prepare_pdf()

        self.assertRegex(assert_instance(report.code, str), r"^00003\.\d{4}/KQ-VTT$")

    def test_the_head_prints_the_number_beside_the_request_code(self):
        self.complete()
        self.run_preparation()
        report = self.report()
        html = self.env["ir.actions.report"]._render_qweb_html(TEST_REPORT_REPORT, report.ids)[0].decode()
        self.assertIn(f"Số/No: {report.code}", html)
        self.assertIn(f"Mã số/Code: {report.request_id.code}", html)
