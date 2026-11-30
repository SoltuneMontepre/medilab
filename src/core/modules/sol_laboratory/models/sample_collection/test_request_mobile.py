from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.services.laboratory_api import api_date

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestMobileBase
else:
    TestRequestMobileBase = object


# Yêu Cầu Thử Nghiệm: what Medilab Mobile reads of a test request, read-only and with the person's rights.
class TestRequestMobile(models.Model, TestRequestMobileBase):
    _name = MODEL_TEST_REQUEST
    _inherit = MODEL_TEST_REQUEST

    def _mobile_detail(self):
        """The test request as the person may see it: its code, status, expected return date, samples with their tests,
        and its reports. Only a person who reads every test request sees the customer and the customer's sample names."""
        self.ensure_one()
        samples_model = self.env[MODEL_SAMPLE]
        tests_model = self.env[MODEL_SAMPLE_TEST]
        reports_model = self.env[MODEL_TEST_REPORT]
        customer_visible = samples_model._customer_visible()
        can_read_samples = samples_model._has_permission("read")
        can_read_tests = tests_model._has_permission("read")
        can_read_reports = reports_model._has_permission("read")
        statuses = dict(self._fields["status"]._description_selection(self.env))
        sample_statuses = dict(samples_model._fields["status"]._description_selection(self.env))
        test_statuses = dict(tests_model._fields["status"]._description_selection(self.env))
        report_statuses = dict(reports_model._fields["status"]._description_selection(self.env))
        samples = self.sample_ids.sorted("id") if can_read_samples else samples_model
        reports = self.report_ids.sorted("version") if can_read_reports else reports_model
        return {
            "id": self.id,
            "code": self.code or "",
            "status": self.status,
            "status_label": statuses.get(self.status or "", ""),
            "request_date": api_date(self.request_date),
            "committed_date": api_date(self.committed_date),
            "priority": bool(self.priority),
            "note": self.note or "",
            "customer": (self.sudo().customer_id.display_name or "") if customer_visible else None,
            "samples": [
                {
                    "id": sample.id,
                    "code": sample.code or "",
                    "sample_type": sample.sample_type_id.display_name or "",
                    "customer_sample_name": (sample.sudo().customer_sample_name or "") if customer_visible else None,
                    "status": sample_statuses.get(sample.status or "", ""),
                    "tests": [
                        {
                            "id": test.id,
                            "code": sample.code or "",
                            "parameter": test.parameter_id.display_name or "",
                            "status": test_statuses.get(test.status or "", ""),
                        }
                        for test in (sample.test_ids.sorted("id") if can_read_tests else ())
                    ],
                }
                for sample in samples
            ],
            "reports": [
                {
                    "id": report.id,
                    "code": report.code or "",
                    "title": report.display_name or "",
                    "version": report.version,
                    "status": report.status,
                    "status_label": report_statuses.get(report.status or "", ""),
                }
                for report in reports
            ],
        }
