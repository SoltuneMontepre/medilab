from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.tests import new_test_user, tagged

from .json_rpc_case import JsonRpcCase
from .plan_proposals import PlanProposesOnly
from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TASK_REASSIGN,
    MODEL_TEST_RESULT,
)

ACCESS_ERROR = "odoo.exceptions.AccessError"
USER_ERROR = "odoo.exceptions.UserError"
RUN = timedelta(minutes=45)
TASK_FIELDS = ["status", "assignee_id", "assigned_by_id", "department_id", "reassign_reason", "write_date"]
EVENT_FIELDS = ["code", "mandatory", "enabled", "write_date"]


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestApiWf03(PlanProposesOnly, JsonRpcCase, ScheduleInvariantsCase):
    """WF-03 API cases: testing tasks and bookings called over HTTP as each role. One AAS machine runs lead in 40
    minutes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slow.status = "under_repair"
        # HTTP requests commit between tests, so allocate a sample test to each case.
        cls.test_fixtures = [cls.new_test() for _ in range(20)]

    def setUp(self):
        super().setUp()
        self.test = type(self).test_fixtures.pop(0)

    def state(self, tests, task):
        """The scheduling state of the tests and the task's assignment, read from the database."""
        return self.graph(tests), task.read(TASK_FIELDS)

    def assign_dialog(self, task, assignee):
        """The head's assign dialog on the task, filled with the assignee and no reason."""
        dialog = self.as_person(self.env[MODEL_TASK_REASSIGN], self.head).with_context(active_ids=task.ids)
        return dialog.create({"department_id": self.department.id, "assignee_id": assignee.id})

    def booked(self, test=None, person=None):
        """The scheduled booking of a test of the person, the tester by default."""
        test = test or self.test
        person = person or self.tester
        self.testing_task(test, person)
        return self.schedule(test, person)

    def test_the_head_assigning_a_testing_task_assigns_its_sample_test(self):
        task = self.testing_task(self.test)
        self.assertEqual((self.test.status, task.status), ("waiting", "open"))
        dialog = self.assign_dialog(task, self.tester)
        self.sign_in(self.head.user_id)

        self.call(MODEL_TASK_REASSIGN, "action_confirm", [dialog.ids])

        self.assertEqual((self.test.status, task.status, task.assignee_id), ("assigned", "assigned", self.tester))

    def test_the_head_cannot_move_a_testing_task_to_another_tester_without_a_reason(self):
        task = self.testing_task(self.test, self.tester)
        dialog = self.assign_dialog(task, self.other_tester)
        before = self.state(self.test, task)
        self.sign_in(self.head.user_id)

        refusal = self.refusal(MODEL_TASK_REASSIGN, "action_confirm", [dialog.ids])

        self.assertEqual(
            refusal, (USER_ERROR, f"Give a reason for moving {task.name} to another person or department.")
        )
        self.assertEqual(self.state(self.test, task), before)

    def test_a_tester_cannot_move_a_testing_task_to_a_colleague(self):
        task = self.testing_task(self.test, self.tester)
        before = self.state(self.test, task)
        self.sign_in(self.tester.user_id)

        name, _message = self.refusal(
            MODEL_TASK, "write", [task.ids, {"assignee_id": self.other_tester.id, "reassign_reason": "Dung is free"}]
        )

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual(self.state(self.test, task), before)

    def test_the_head_approving_a_proposed_booking_schedules_it(self):
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids
        self.assertEqual(booking.status, "proposed")
        self.sign_in(self.head.user_id)

        self.call(MODEL_SAMPLE_TEST, "action_approve_booking", [self.test.ids])

        self.assertEqual((booking.status, booking.starts_at, booking.ends_at), ("scheduled", MONDAY, MONDAY + RUN))
        self.assert_schedule_invariants(self.test)

    def test_a_tester_cannot_approve_their_proposed_booking(self):
        self.testing_task(self.test, self.tester)
        before = self.graph(self.test)
        self.sign_in(self.tester.user_id)

        name, _message = self.refusal(MODEL_SAMPLE_TEST, "action_approve_booking", [self.test.ids])

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual(self.graph(self.test), before)
        self.assertEqual(self.test.booking_ids.status, "proposed")

    def test_a_booking_cannot_be_moved_onto_another_booking_of_its_machine(self):
        booking = self.booked()
        other_test = self.new_test()
        other = self.booked(other_test, self.other_tester)
        self.assertEqual((other.machine_id, other.starts_at), (self.fast, MONDAY + RUN))
        tests = self.test | other_test
        before = self.graph(tests)
        self.sign_in(self.tester.user_id)

        name, message = self.refusal(
            MODEL_MACHINE_BOOKING, "write", [booking.ids, {"starts_at": fields.Datetime.to_string(other.starts_at)}]
        )

        self.assertEqual(name, USER_ERROR)
        self.assertIn(f"{self.fast.display_name} is not free for {booking.display_name} at that time.", message)
        self.assertEqual(self.graph(tests), before)

    def test_a_tester_starting_their_scheduled_booking_puts_it_in_progress(self):
        booking = self.booked()
        self.assertEqual(booking.status, "scheduled")
        self.sign_in(self.tester.user_id)

        self.call(MODEL_MACHINE_BOOKING, "action_start", [booking.ids])

        self.assertEqual(booking.status, "in_progress")

    def test_entering_the_first_result_puts_an_assigned_sample_test_in_testing(self):
        self.grant(self.tester, "test_result.read.all", "test_result.create.all")
        self.booked()
        self.assertEqual(self.test.status, "assigned")
        self.sign_in(self.tester.user_id)

        self.call(MODEL_TEST_RESULT, "create", [[{"sample_test_id": self.test.id, "value": 0.008}]])

        self.assertEqual(self.test.status, "testing")

    def test_a_tester_ending_their_booking_in_progress_marks_it_done(self):
        booking = self.booked()
        self.as_person(booking, self.tester).action_start()
        self.assertEqual(booking.status, "in_progress")
        self.sign_in(self.tester.user_id)

        self.call(MODEL_MACHINE_BOOKING, "action_done", [booking.ids])

        self.assertEqual(booking.status, "done")

    def test_a_proposed_booking_cannot_be_started(self):
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids
        before = self.graph(self.test)
        self.sign_in(self.tester.user_id)

        refusal = self.refusal(MODEL_MACHINE_BOOKING, "action_start", [booking.ids])

        self.assertEqual(refusal, (USER_ERROR, "Only a scheduled booking can be started."))
        self.assertEqual(self.graph(self.test), before)
        self.assertEqual(booking.status, "proposed")

    def test_a_scheduled_booking_cannot_be_ended_before_it_starts(self):
        booking = self.booked()
        before = self.graph(self.test)
        self.sign_in(self.tester.user_id)

        refusal = self.refusal(MODEL_MACHINE_BOOKING, "action_done", [booking.ids])

        self.assertEqual(refusal, (USER_ERROR, "Only a booking in progress can be done."))
        self.assertEqual(self.graph(self.test), before)
        self.assertEqual(booking.status, "scheduled")

    def test_the_administrator_cannot_turn_a_mandatory_event_off(self):
        administrator = new_test_user(
            self.env, login="wf03.api.administrator", groups="base.group_user,sol_laboratory.group_role_administrator"
        )
        event = self.env.ref("sol_laboratory.event_test_result_rejected")
        before = event.read(EVENT_FIELDS)
        self.sign_in(administrator)

        refusal = self.refusal(MODEL_MAIL_MESSAGE_SUBTYPE, "write", [event.ids, {"enabled": False}])

        self.assertEqual(refusal, (USER_ERROR, "A mandatory event cannot be turned off."))
        self.assertEqual(event.read(EVENT_FIELDS), before)

    def test_a_tester_cannot_turn_a_notification_event_off(self):
        event = self.env.ref("sol_laboratory.event_task_reminder")
        before = event.read(EVENT_FIELDS)
        self.sign_in(self.tester.user_id)

        name, _message = self.refusal(MODEL_MAIL_MESSAGE_SUBTYPE, "write", [event.ids, {"enabled": False}])

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual(event.read(EVENT_FIELDS), before)
