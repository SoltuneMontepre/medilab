from datetime import UTC, datetime, timedelta
import re
from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .json_rpc_case import JsonRpcCase
from .signing_ready import signing_code
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE_TEST_OUTSOURCE,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_SUBCONTRACT_DISPATCH_HANDOVER,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
    MODEL_TEST_RESULT_REJECT,
)

USER_ERROR = "odoo.exceptions.UserError"
ACCESS_ERROR = "odoo.exceptions.AccessError"
REASON = "The AAS is under repair and the customer needs the lead result before an inspection."
REJECTION = "The blank was contaminated; measure it again."
# Days Northern takes to send results back.
TURNAROUND_DAYS = 3


@tagged("post_install", "-at_install")
class TestApiWf05(JsonRpcCase, DispatchCase):
    """WF-05 API cases: outsourcing, dispatches and subcontractor results called over HTTP as each role."""

    def outsource_wizard(self, way, reason: str | bool = False):
        """The id of the outsourcing wizard the signed-in person fills for the lead test."""
        return self.call(
            MODEL_SAMPLE_TEST_OUTSOURCE,
            "create",
            [{"sample_test_id": self.test.id, "parameter_method_id": way.id, "reason": reason}],
        )

    def outsourcing_refusal(self, way, reason: str | bool = False):
        return self.refusal(MODEL_SAMPLE_TEST_OUTSOURCE, "action_outsource", [[self.outsource_wizard(way, reason)]])

    def assert_not_outsourced(self, status):
        self.assertEqual(self.test.status, status)
        self.assertFalse(self.test.dispatch_ids)

    def test_the_head_accepts_a_suggestion_and_the_test_is_outsourced_into_a_draft_dispatch(self):
        self.sign_in(self.head.user_id)

        action = self.call(
            MODEL_SAMPLE_TEST_OUTSOURCE, "action_outsource", [[self.outsource_wizard(self.northern_way)]]
        )

        dispatch = self.test.dispatch_ids
        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual((dispatch.subcontractor_id, dispatch.status), (self.northern, "draft"))
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_SUBCONTRACT_DISPATCH, dispatch.id))

    def test_a_way_that_is_not_subcontracted_is_refused_and_the_test_stays_assigned(self):
        self.sign_in(self.head.user_id)

        error, message = self.outsourcing_refusal(self.pair)

        self.assertEqual(error, USER_ERROR)
        self.assertEqual(
            message,
            f"{self.pair.display_name} is not a subcontracted way of testing "
            f"{self.test.display_name} whose subcontractor can be chosen for it.",
        )
        self.assert_not_outsourced("assigned")

    def test_a_tester_cannot_outsource_a_sample_test(self):
        self.sign_in(self.tester.user_id)

        error, _message = self.outsourcing_refusal(self.northern_way)

        self.assertEqual(error, ACCESS_ERROR)
        self.assert_not_outsourced("assigned")

    def test_a_test_in_testing_is_not_outsourced_straight_away(self):
        now = datetime.now(UTC).replace(tzinfo=None)
        days_to_monday = (7 - now.weekday()) % 7 + 7
        start = (now + timedelta(days=days_to_monday)).replace(hour=8, minute=0, second=0, microsecond=0)
        with freeze_time(start):
            self.test.due_date = start + timedelta(days=7)
            booking = self.schedule(self.test, self.tester)
            self.as_person(booking, self.tester).action_start()
        self.test.outsourcing_suggested = False
        self.sign_in(self.head.user_id)

        refused = self.outsourcing_refusal(self.northern_way, REASON)

        self.assertEqual(
            refused,
            (
                USER_ERROR,
                "Only a waiting or assigned sample test can be outsourced straight away: "
                f"{self.test.display_name}",
            ),
        )
        self.assert_not_outsourced("testing")

    def test_the_sample_delivery_staff_hand_over_a_draft_dispatch_and_it_is_sent(self):
        self.northern_way.turnaround_days = TURNAROUND_DAYS
        dispatch = self.outsource()
        dispatch.courier_id = self.courier
        self.sign_in(self.courier.user_id)

        handover = self.call(MODEL_SUBCONTRACT_DISPATCH_HANDOVER, "create", [{"dispatch_id": dispatch.id}])
        self.call(MODEL_SUBCONTRACT_DISPATCH_HANDOVER, "action_hand_over", [[handover]])

        self.assertEqual(dispatch.status, "sent")
        # The courier hands the dispatch over on their own day.
        self.assertEqual(dispatch.sent_date, fields.Date.context_today(dispatch.with_user(self.courier.user_id)))
        self.assertEqual(dispatch.courier_id, self.courier)
        self.assertEqual(
            dispatch.expected_date,
            self.env[MODEL_TEST_REQUEST]._date_after_working_days(dispatch.sent_date, TURNAROUND_DAYS),
        )

    def test_the_head_cancels_a_draft_dispatch_and_its_test_stays_outsourced(self):
        dispatch = self.outsource()
        self.sign_in(self.head.user_id)

        self.call(MODEL_SUBCONTRACT_DISPATCH, "action_cancel", [[dispatch.id]])

        self.assertEqual((dispatch.status, self.test.status), ("cancelled", "outsourced"))

    def test_a_received_dispatch_whose_test_has_a_result_is_not_cancelled(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.enter_on_portal(dispatch, "0.008")
        self.sign_in(self.head.user_id)

        refused = self.refusal(MODEL_SUBCONTRACT_DISPATCH, "action_cancel", [[dispatch.id]])

        self.assertEqual(refused, (USER_ERROR, "Only a draft or sent dispatch can be cancelled."))
        self.assertEqual(dispatch.status, "received")

    def test_a_result_entered_on_the_portal_moves_the_test_to_result_entered(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in(self.northern_user)
        page = f"/my/dispatches/{dispatch.id}"
        token = re.search(r'name="csrf_token" value="([^"]+)"', self.url_open(page).text)
        if token is None:
            self.fail("The dispatch page has no CSRF token.")

        self.url_open(
            f"{page}/results",
            data={"csrf_token": token.group(1), "sample_test_id": str(self.test.id), "value": "0.008"},
        )

        self.env.invalidate_all()
        result = self.test.result_ids
        self.assertEqual(self.test.status, "result_entered")
        self.assertEqual((result.value, result.status, result.entered_by_id), (0.008, "requested", self.northern_user))

    def test_the_head_approves_the_subcontractor_result_with_a_signing_code_and_the_test_is_approved(self):
        result = self.enter_on_portal(self.receive_dispatch(self.outsource()), "0.008")
        self.as_person(result, self.head).conclusion = "pass"
        self.sign_in(self.head.user_id)

        # A browser session has no open signing window, so the Sign button asks for a code first.
        step = self.call(MODEL_TEST_RESULT, "action_request_sign", [[result.id]])["res_id"]
        self.call(MODEL_SIGNING_CONFIRMATION, "write", [[step], {"code": signing_code()}])
        self.call(MODEL_SIGNING_CONFIRMATION, "action_confirm", [[step]])

        self.assertEqual((result.status, self.test.status), ("approved", "approved"))

    def test_the_head_rejects_the_subcontractor_result_and_the_test_is_outsourced_again(self):
        result = self.enter_on_portal(self.receive_dispatch(self.outsource()), "7")
        self.sign_in(self.head.user_id)

        wizard = self.call(MODEL_TEST_RESULT_REJECT, "create", [{"result_id": result.id, "reason": REJECTION}])
        self.call(MODEL_TEST_RESULT_REJECT, "action_reject", [[wizard]])

        self.assertEqual((result.status, self.test.status), ("rejected", "outsourced"))
        self.assertEqual(result._approval_rejection_reason(), REJECTION)
