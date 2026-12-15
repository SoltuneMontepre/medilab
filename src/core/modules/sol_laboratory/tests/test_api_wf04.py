from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tools import mute_logger

from .json_rpc_case import JsonRpcCase
from .scheduling_case import MONDAY
from .signing_ready import signing_code
from .test_result_sanity_check import SanityCheckCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_REGULATION_LIMIT,
    MODEL_SAMPLE_TEST,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_TEST_RESULT,
    MODEL_TESTING_METHOD_STEP,
)

ACCESS_ERROR = "odoo.exceptions.AccessError"
USER_ERROR = "odoo.exceptions.UserError"
VALIDATION_ERROR = "odoo.exceptions.ValidationError"
STEP = {"sequence": 1, "duration_minutes": 15, "instruction": "Weigh the sample."}
CANCELLATION = "Mẫu không đủ thể tích để phân tích chì."
CANCEL_REFUSAL = "Only a waiting, assigned or testing sample test can be cancelled: %s"
REJECTION = "The blank read above the limit of detection."


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestApiWf04(JsonRpcCase, SanityCheckCase):
    """WF-04 API cases: method steps, results and sample test cancellation called over HTTP as each role. The lead
    method has step 1, and the lead test of the received sample is assigned to the tester."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.step = cls.env[MODEL_TESTING_METHOD_STEP].create({**STEP, "method_id": cls.method.id})

    def sign(self, result):
        """The Sign button of the result form: it asks for a code of the signing authenticator, which signs."""
        code_step = self.call(MODEL_TEST_RESULT, "action_request_sign", [result.ids])
        self.call(MODEL_SIGNING_CONFIRMATION, "write", [[code_step["res_id"]], {"code": signing_code()}])
        self.call(MODEL_SIGNING_CONFIRMATION, "action_confirm", [[code_step["res_id"]]])

    def sent(self):
        """The tester's lead result, sent for approval."""
        result = self.enter()
        self.send(result)
        return result

    # Testing method steps

    def test_a_second_step_with_a_number_its_method_already_has_is_refused(self):
        self.sign_in(self.env.ref("base.user_admin"))

        with mute_logger("odoo.sql_db"):
            name, message = self.refusal(MODEL_TESTING_METHOD_STEP, "create", [{**STEP, "method_id": self.method.id}])

        self.assertEqual(name, VALIDATION_ERROR)
        self.assertEqual(
            message, "The operation cannot be completed: Two steps of a testing method cannot have the same number."
        )
        self.assertEqual(self.method.step_ids, self.step)

    def test_a_tester_cannot_change_a_step_of_a_testing_method(self):
        self.sign_in(self.tester.user_id)

        name, _message = self.refusal(MODEL_TESTING_METHOD_STEP, "write", [self.step.ids, {"duration_minutes": 20}])

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual(self.step.duration_minutes, 15)

    # Regulations and limits

    def test_a_result_compared_with_a_regulation_is_not_sent_without_its_assessment(self):
        result = self.enter(conclusion=False)
        self.sign_in(self.tester.user_id)

        name, message = self.refusal(MODEL_TEST_RESULT, "action_request_sign", [result.ids])

        self.assertEqual(name, USER_ERROR)
        self.assertEqual(
            message, "Assess the result against the regulation as pass, fail or insufficient basis before sending it."
        )
        self.assertEqual((result.status, self.test.status, self.task.status), ("none", "testing", "assigned"))

    def test_a_tester_cannot_change_a_limit_of_a_regulation(self):
        self.sign_in(self.tester.user_id)

        name, _message = self.refusal(MODEL_REGULATION_LIMIT, "write", [self.limit.ids, {"max_value": 0.05}])

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual(self.limit.max_value, 0.01)

    # Unusual result warning

    def test_a_person_who_cannot_read_results_does_not_read_the_warning_the_head_reads(self):
        self.approved_results()
        result = self.enter(value=0.0062)
        self.send(result)
        self.sign_in(self.head.user_id)
        (shown,) = self.call(MODEL_TEST_RESULT, "read", [result.ids, ["check_warning"]])
        self.assertIn("standard deviations", shown["check_warning"])
        self.sign_in(self.chemist.user_id)

        name, _message = self.refusal(MODEL_TEST_RESULT, "read", [result.ids, ["check_warning"]])

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual((result.status, result.check_warning), ("requested", shown["check_warning"]))

    # Sample test cancellation

    def test_the_head_cancels_an_assigned_sample_test_with_its_task_and_booking(self):
        booking = self.schedule(self.test, self.tester)
        self.assertEqual((self.test.status, booking.status), ("assigned", "scheduled"))
        self.sign_in(self.head.user_id)

        self.call(MODEL_SAMPLE_TEST, "action_cancel", [self.test.ids, CANCELLATION])

        self.assertEqual(
            (self.test.status, self.test.cancel_reason, self.test.cancelled_by_id),
            ("cancelled", CANCELLATION, self.head),
        )
        self.assertEqual((self.task.status, booking.status), ("cancelled", "cancelled"))

    def test_a_sample_test_with_an_approved_result_cannot_be_cancelled(self):
        self.approve(self.sent())
        self.sign_in(self.head.user_id)

        name, message = self.refusal(MODEL_SAMPLE_TEST, "action_cancel", [self.test.ids, CANCELLATION])

        self.assertEqual(name, USER_ERROR)
        self.assertEqual(message, CANCEL_REFUSAL % self.test.display_name)
        self.assertEqual((self.test.status, self.test.cancel_reason), ("approved", False))

    def test_a_tester_cannot_cancel_a_sample_test(self):
        self.sign_in(self.tester.user_id)

        name, _message = self.refusal(MODEL_SAMPLE_TEST, "action_cancel", [self.test.ids, CANCELLATION])

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual((self.test.status, self.test.cancel_reason, self.task.status), ("assigned", False, "assigned"))

    def test_a_sample_test_whose_result_awaits_approval_cannot_be_cancelled(self):
        self.sent()
        self.sign_in(self.head.user_id)

        name, message = self.refusal(MODEL_SAMPLE_TEST, "action_cancel", [self.test.ids, CANCELLATION])

        self.assertEqual(name, USER_ERROR)
        self.assertEqual(message, CANCEL_REFUSAL % self.test.display_name)
        self.assertEqual((self.test.status, self.test.cancel_reason), ("result_entered", False))

    # Sending, approving and rejecting a result

    def test_sending_a_result_moves_its_sample_test_to_result_entered(self):
        result = self.enter()
        self.assertEqual(self.test.status, "testing")
        self.sign_in(self.tester.user_id)

        self.sign(result)

        self.assertEqual((result.status, self.test.status, self.task.status), ("requested", "result_entered", "done"))

    def test_rejecting_a_sent_result_returns_its_sample_test_to_testing(self):
        result = self.sent()
        self.sign_in(self.head.user_id)

        self.call(MODEL_TEST_RESULT, "action_reject", [result.ids, REJECTION])

        self.assertEqual((result.status, self.test.status), ("rejected", "testing"))
        retest = self.test._testing_task()
        self.assertEqual((retest.status, retest.assignee_id), ("assigned", self.tester))
        self.assertIn(REJECTION, str(retest.note))

    def test_the_tester_who_sent_a_result_cannot_approve_it(self):
        result = self.sent()
        head_role = self.signing_chain().level_ids.sorted("sequence")[-1].role_id
        self.sign_in(self.tester.user_id)

        name, message = self.refusal(MODEL_TEST_RESULT, "action_request_sign", [result.ids])

        self.assertEqual(name, USER_ERROR)
        self.assertEqual(
            message,
            f"Only people with the role {head_role.name}, or the role of a later level, can act at this level.",
        )
        self.assertEqual((result.status, self.test.status), ("requested", "result_entered"))

    def test_the_tester_cannot_withdraw_an_approved_result(self):
        result = self.sent()
        self.approve(result)
        self.sign_in(self.tester.user_id)

        name, message = self.refusal(MODEL_TEST_RESULT, "action_withdraw", [result.ids])

        self.assertEqual(
            (name, message),
            (USER_ERROR, "The process of the document is completed, so a signature cannot be withdrawn."),
        )
        self.assertEqual((result.status, self.test.status), ("approved", "approved"))

    # The sample follows its tests

    def test_sending_the_last_open_result_of_a_sample_moves_it_to_awaiting_approval(self):
        arsenic = self.add_test()
        self.approve(self.sent())
        result = self.enter(test=arsenic)
        self.assertEqual(self.sample.status, "testing")
        self.sign_in(self.tester.user_id)

        self.sign(result)

        self.assertEqual((result.status, arsenic.status), ("requested", "result_entered"))
        self.assertEqual((self.sample.status, self.request.status), ("awaiting_approval", "awaiting_approval"))

    def test_approving_the_last_result_of_a_sample_completes_it(self):
        result = self.sent()
        self.assertEqual(self.sample.status, "awaiting_approval")
        self.sign_in(self.head.user_id)

        self.sign(result)

        self.assertEqual((result.status, self.test.status), ("approved", "approved"))
        self.assertEqual((self.sample.status, self.request.status), ("completed", "completed"))

    # The booking a result was measured in

    def test_sending_a_result_ends_the_booking_it_was_measured_in(self):
        booking = self.schedule(self.test, self.tester)
        result = self.enter()
        self.assertEqual(booking.status, "in_progress")
        self.sign_in(self.tester.user_id)

        self.sign(result)

        self.assertEqual((result.status, booking.status), ("requested", "done"))
