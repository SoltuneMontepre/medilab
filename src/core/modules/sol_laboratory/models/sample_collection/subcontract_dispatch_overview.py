from datetime import date
from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.approvals import STATE_REJECTED
from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.constants.portal import PORTAL_VIEW_DUE, PORTAL_VIEWS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchBase
else:
    SubcontractDispatchBase = object


# Phiếu Gửi Thầu Phụ: the work a subcontractor's person sees on the portal home.
class SubcontractDispatchOverview(models.Model, SubcontractDispatchBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    @api.model
    def _portal_work(self, dispatches, user):
        """The dispatches to receive by date sent, those whose results are due by expected date with their tests
        still waiting for a result, and the overdue ones of both."""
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
        return awaiting, due, overdue, open_tests

    @api.model
    def _portal_listed(self, user, view=None):
        """The dispatches the Dispatches page lists for a status or for one of the portal home's figures."""
        if view not in PORTAL_VIEWS:
            return self._portal_dispatches(user, status=view)
        dispatches = self._portal_dispatches(user)
        _awaiting, due, overdue, _open_tests = self._portal_work(dispatches, user)
        shown = due if view == PORTAL_VIEW_DUE else overdue
        return dispatches.filtered(lambda dispatch: dispatch in shown)

    @api.model
    def _portal_overview(self, user):
        """The dispatches to receive, those whose results are due, the rejected results to enter again and the
        figures of all the dispatches of the portal user's subcontractor; samples only by lab code."""
        dispatches = self._portal_dispatches(user)
        awaiting, due, overdue, open_tests = self._portal_work(dispatches, user)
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
