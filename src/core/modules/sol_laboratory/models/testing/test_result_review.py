from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.approvals import DECISION_REJECTED
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultBase
else:
    TestResultBase = object


# Kết Quả Thử Nghiệm: a rejected result stays on record with its review, which whoever opens the result reads.
class TestResult(models.Model, TestResultBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # Name of the person who rejected the result, as it was when they rejected it.
        rejected_by = fields.Char(string="Rejected By", compute="_compute_review", compute_sudo=True)
        # When the result was rejected.
        rejected_at = fields.Datetime(string="Rejected At", compute="_compute_review", compute_sudo=True)
        # Why the result was rejected.
        rejection_reason = fields.Text(string="Rejection Reason", compute="_compute_review", compute_sudo=True)

    def _compute_review(self):
        for result in self:
            rejection = (
                result._approval_open_rows().filtered(lambda row: row.decision == DECISION_REJECTED).sorted("id")[-1:]
                if result.id
                else None
            )
            result.rejected_by = rejection.signer_name if rejection else False
            result.rejected_at = rejection.create_date if rejection else False
            result.rejection_reason = rejection.reason if rejection else False
