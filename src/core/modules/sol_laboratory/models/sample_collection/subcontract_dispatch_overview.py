from datetime import date
from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.approvals import STATE_REJECTED
from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchBase
else:
    SubcontractDispatchBase = object


# Phiếu Gửi Thầu Phụ: the work a subcontractor's person sees on the portal home.
class SubcontractDispatchOverview(models.Model, SubcontractDispatchBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    @api.model
    def _portal_overview(self, user):
        """The dispatches to receive, those whose results are due, the rejected results to enter again and the
        figures of all the dispatches of the portal user's subcontractor; samples only by lab code."""
        dispatches = self._portal_dispatches(user)
        today = fields.Date.context_today(self.with_user(user))
        awaiting = dispatches.filtered(lambda dispatch: dispatch.status == "sent").sorted(
            lambda dispatch: (dispatch.sent_date or date.min, dispatch.id)
        )
        received = dispatches.filtered(lambda dispatch: dispatch.status == "received")
        open_tests = {dispatch: dispatch._portal_open_tests() for dispatch in received}
        due = received.filtered(lambda dispatch: bool(open_tests[dispatch])).sorted(
            lambda dispatch: (dispatch.expected_date or date.max, dispatch.id)
        )
        overdue = (awaiting | due).filtered(lambda dispatch: dispatch.expected_date and dispatch.expected_date < today)
        rejected = []
        for dispatch in due:
            for test in open_tests[dispatch]:
                result = test.result_ids.filtered(
                    lambda result: result.is_reported and not result.is_replaced and result.status == STATE_REJECTED
                )[-1:]
                if result:
                    rejected.append(
                        {
                            "dispatch": dispatch,
                            "test": test,
                            "result": result,
                            "reason": result._approval_rejection_reason(),
                        }
                    )
        return {
            "awaiting": awaiting,
            "due": [
                {"dispatch": dispatch, "open": len(open_tests[dispatch]), "overdue": dispatch in overdue}
                for dispatch in due
            ],
            "rejected": rejected,
            "overdue": overdue,
            "count": len(dispatches),
        }

    def _portal_open_tests(self):
        """The outsourced tests of the dispatch still waiting for the subcontractor's result, rejected ones included."""
        return self.sample_test_ids.filtered(
            lambda test: (
                test.status == "outsourced"
                and not test.result_ids.filtered(lambda result: result.is_reported and result.status != STATE_REJECTED)
            )
        )
