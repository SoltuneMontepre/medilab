from typing import TYPE_CHECKING

from odoo import api, models
from odoo.fields import Domain
from odoo.tools import format_date

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_RES_USERS,
    MODEL_SAMPLE,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_DISPATCH_OVERDUE,
    EVENT_DISPATCH_SENT,
    EVENT_DISPATCH_TEST_CANCELLED,
)
from odoo.addons.sol_laboratory.models.sample_collection.subcontract_dispatch import SENT_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchBase
else:
    SubcontractDispatchBase = object

PORTAL_GROUP = "base.group_portal"


# Phiếu Gửi Thầu Phụ: the notices its subcontractor's people get. They name the dispatch, lab codes and parameters,
# never the customer.
class SubcontractDispatchNotice(models.Model, SubcontractDispatchBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    def _subcontractor_people(self):
        """The contacts of the portal users who work for the dispatch's subcontractor."""
        self.ensure_one()
        company = self.sudo().subcontractor_id.partner_id.commercial_partner_id
        users = (
            self.env[MODEL_RES_USERS]
            .sudo()
            .search(
                Domain("share", "=", True)
                & Domain("group_ids", "in", self.env.ref(PORTAL_GROUP).ids)
                & Domain("partner_id.commercial_partner_id", "=", company.id)
            )
        )
        return users.partner_id

    def _notify_subcontractor(self, code, key, body):
        """Tell the subcontractor's people once for the key, titled with the event and the dispatch's code, as the
        subject of their emails is."""
        self.ensure_one()
        people = self._subcontractor_people()
        event = self.env[MODEL_MAIL_MESSAGE_SUBTYPE]._event(code)
        if not people or not event:
            return self.env[MODEL_MAIL_MESSAGE]

        def subject(env):
            return f"{event.with_env(env).name} – {self.code}"

        return self.env[MODEL_MAIL_MESSAGE].raise_event(code, self, key, body, subject=subject, partners=people)

    def _notify_sent(self):
        """The subcontractor learns the dispatch is on its way, with its number of tests and when results are due."""
        for dispatch in self.sudo():
            count = len(dispatch.sample_test_ids)

            def body(env, dispatch=dispatch, count=count):
                expected = format_date(env, dispatch.expected_date)
                if count == 1:
                    return env._(
                        "Dispatch %(dispatch)s with 1 sample test is on its way to you. Its results are expected by "
                        "%(date)s.",
                        dispatch=dispatch.code,
                        date=expected,
                    )
                return env._(
                    "Dispatch %(dispatch)s with %(count)s sample tests is on its way to you. Its results are expected "
                    "by %(date)s.",
                    dispatch=dispatch.code,
                    count=count,
                    date=expected,
                )

            dispatch._notify_subcontractor(EVENT_DISPATCH_SENT, f"subcontract_dispatch:{dispatch.id}:sent", body)

    def _notify_tests_cancelled(self, tests):
        """Each cancelled test of a sent or received dispatch is told to its subcontractor by its lab code and
        parameter, so the subcontractor stops testing it."""
        for dispatch in self.sudo().filtered(lambda dispatch: dispatch.status in SENT_STATUSES):
            for test in tests.sudo() & dispatch.sample_test_ids:

                def body(env, dispatch=dispatch, test=test):
                    return env._(
                        "The laboratory cancelled %(parameter)s of sample %(sample)s in dispatch %(dispatch)s. Do not "
                        "test it or enter its result.",
                        parameter=test.parameter_id.with_env(env).name,
                        sample=test.sample_id.code,
                        dispatch=dispatch.code,
                    )

                dispatch._notify_subcontractor(
                    EVENT_DISPATCH_TEST_CANCELLED, f"subcontract_dispatch:{dispatch.id}:test_cancelled:{test.id}", body
                )

    @api.model
    def _overdue_domain(self):
        """The dispatches awaiting receipt or received whose expected date has passed."""
        today = self.env[MODEL_SAMPLE]._company_today()
        return Domain("status", "in", SENT_STATUSES) & Domain("expected_date", "<", today)

    def _is_overdue(self):
        """True when the dispatch awaits receipt, or still has tests waiting for a result, past its expected date, as
        the subcontractor's portal counts it."""
        self.ensure_one()
        dispatch = self.sudo()
        today = self.env[MODEL_SAMPLE]._company_today()
        if dispatch.status not in SENT_STATUSES or not dispatch.expected_date or dispatch.expected_date >= today:
            return False
        return dispatch.status == "sent" or bool(dispatch._portal_open_tests())

    def _notify_overdue(self):
        """Tell the subcontractor, once per dispatch, that its results are past the expected date."""
        for dispatch in self.sudo().filtered(lambda dispatch: dispatch._is_overdue()):

            def body(env, dispatch=dispatch):
                return env._(
                    "The results of dispatch %(dispatch)s were expected by %(date)s and are overdue. Enter them on the "
                    "portal, or tell the laboratory when to expect them.",
                    dispatch=dispatch.code,
                    date=format_date(env, dispatch.expected_date),
                )

            dispatch._notify_subcontractor(EVENT_DISPATCH_OVERDUE, f"subcontract_dispatch:{dispatch.id}:overdue", body)
