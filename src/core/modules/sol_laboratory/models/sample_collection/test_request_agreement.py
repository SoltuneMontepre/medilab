from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_PLAN_REVISION_MOVE, MODEL_SAMPLE_TEST, MODEL_TEST_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestAgreementBase
else:
    TestRequestAgreementBase = object


# Yêu Cầu Thử Nghiệm: the tests whose move in a plan revision waits for the customer's agreement to a later date, as
# Sales may see them: how many, and the day the last would finish, never their machine, tester or times.
class TestRequestAgreement(models.Model, TestRequestAgreementBase):
    _inherit = MODEL_TEST_REQUEST

    if not TYPE_CHECKING:
        # How many tests of the request a plan revision holds back until the customer agrees to a later date.
        waiting_agreement_count = fields.Integer(compute="_compute_waiting_agreement")
        # The day the last of those tests would finish if the customer agreed, in the laboratory's time zone.
        waiting_agreement_day = fields.Date(compute="_compute_waiting_agreement")

    def _compute_waiting_agreement(self):
        moves = (
            self.env[MODEL_PLAN_REVISION_MOVE]
            .sudo()
            .search(
                [
                    ("status", "=", "held_back"),
                    ("revision_id.status", "=", "proposed"),
                    ("booking_id.sample_test_id.sample_id.request_id", "in", self.ids),
                ]
            )
        )
        tests = self.env[MODEL_SAMPLE_TEST]
        for request in self:
            own = moves.filtered(lambda move, request=request: move.booking_id.sample_test_id.sample_id.request_id == request)
            request.waiting_agreement_count = len(own.booking_id.sample_test_id)
            request.waiting_agreement_day = tests._local_day(max(own.mapped("ends_at"))) if own else False
