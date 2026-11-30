from datetime import date
from unittest.mock import patch

from odoo.tests import tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.laboratory_files import NOT_FOUND
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE


@tagged("post_install", "-at_install")
class TestMedilabMobileTestRequests(ReportCase, PhoneCalls):
    """Read-only test requests on Medilab Mobile: readers see the request's code, status, expected return date,
    samples, tests and readable reports, while testers cannot read test requests and never see the customer."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.grant(cls.lab_head, "sample.read.all", "sample_test.read.all")
        for person in (cls.lab_head, cls.tester):
            person.user_id.password = PASSWORD
        cls.sales = cls.create_person(
            "Nguyen Thi Sales",
            login="sales.request",
            permissions=(
                "customer.read.all",
                "test_request.read.all",
                "sample.read.all",
                "sample_test.read.all",
            ),
        )
        cls.sales.user_id.password = PASSWORD

    def test_readers_see_request_samples_tests_and_reports_according_to_permissions(self):
        self.request.committed_date = date(2026, 12, 15)
        self.request.note = "Keep sample chilled at 4 C."
        self.complete()
        report = self.report()
        self.prepare(report)

        as_lab_head = self.answered(self.on_phone(self.lab_head, "GET", f"/test-requests/{self.request.id}"))
        as_sales = self.answered(self.on_phone(self.sales, "GET", f"/test-requests/{self.request.id}"))
        doc = self.answered(self.on_phone(self.lab_head, "GET", f"/documents/medilab.test.request/{self.request.id}"))

        self.assertEqual(as_lab_head["code"], self.request.code)
        self.assertEqual(as_lab_head["committed_date"], "2026-12-15")
        self.assertEqual(as_lab_head["note"], "Keep sample chilled at 4 C.")
        self.assertEqual(as_lab_head["customer"], self.customer.display_name)
        [sample] = as_lab_head["samples"]
        self.assertEqual(sample["code"], self.sample.code)
        self.assertEqual(sample["customer_sample_name"], self.sample.customer_sample_name)
        [test] = sample["tests"]
        self.assertEqual((test["id"], test["parameter"]), (self.test.id, self.parameter.display_name))
        self.assertEqual([item["id"] for item in as_lab_head["reports"]], [report.id])
        # Sales lacks test_report.read.all, so reports is empty without raising AccessError.
        self.assertEqual(as_sales["reports"], [])
        self.assertEqual(doc["screen"], "test_request")

    def test_testers_get_not_found_and_customer_is_hidden_when_customer_visible_is_false(self):
        self.assertApiRefused(NOT_FOUND, self.on_phone(self.tester, "GET", f"/test-requests/{self.request.id}"))

        with patch.object(type(self.env[MODEL_SAMPLE]), "_customer_visible", return_value=False):
            masked = self.answered(self.on_phone(self.lab_head, "GET", f"/test-requests/{self.request.id}"))

        self.assertIsNone(masked["customer"])
        self.assertIsNone(masked["samples"][0]["customer_sample_name"])
