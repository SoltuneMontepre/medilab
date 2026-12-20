from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestReportLanguageBase
else:
    TestRequestReportLanguageBase = object


# Yêu Cầu Thử Nghiệm: a changed report language reaches the request's draft reports.
class TestRequestReportLanguage(models.Model, TestRequestReportLanguageBase):
    _inherit = MODEL_TEST_REQUEST

    def write(self, vals):
        result = super().write(vals)
        if "report_language" in vals:
            self.env[MODEL_TEST_REPORT]._follow_request_language(self)
        return result
