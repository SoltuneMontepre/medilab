from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import REVIEW_OVERRUN_ACTION

LATE = MONDAY + timedelta(hours=1)
REVIEW_TYPE = "sol_laboratory.task_type_overrun_review"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOverrunReviewTask(PlanProposesOnly, ResultCase):
    """The tester's lead test runs on AAS 1 from Monday 08:00 and is still measuring an hour later; the head of the
    department reviews what the tester reports about its end in a task."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slow.status = "under_repair"
        cls.department.manager_id = cls.head.employee_id

    def setUp(self):
        super().setUp()
        self.booking = self.schedule(self.test, self.tester)
        self.booking.with_user(self.tester.user_id).action_start()

    def report(self, person, estimated_end=None, cannot_estimate=False):
        self.env[MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE].with_user(person.user_id).create(
            {
                "booking_id": self.booking.id,
                "estimated_end": estimated_end,
                "cannot_estimate": cannot_estimate,
                "note": "The digest needs a second run.",
            }
        ).action_confirm()
        self.booking.invalidate_recordset()

    def review_tasks(self):
        return self.env[MODEL_TASK].search(
            [
                ("type_id", "=", self.env.ref(REVIEW_TYPE).id),
                ("document_model", "=", MODEL_MACHINE_BOOKING),
                ("document_id", "=", self.booking.id),
            ]
        )

    @freeze_time(LATE)
    def test_a_reported_end_gives_the_head_a_task_due_soon_that_accepting_ends(self):
        self.report(self.tester, MONDAY + timedelta(hours=3))

        task = self.review_tasks()
        self.assertEqual(len(task), 1)
        self.assertEqual(
            (task.department_id, task.assignee_id, task.status, task.action),
            (self.department, self.head, "assigned", REVIEW_OVERRUN_ACTION),
        )
        self.assertEqual(task.deadline, LATE + timedelta(hours=2))
        action = task.with_user(self.head.user_id).action_open_document()
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_MACHINE_BOOKING, self.booking.id))

        self.booking.with_user(self.head.user_id).action_accept_overrun_estimate()

        self.assertEqual(task.status, "done")

    @freeze_time(LATE)
    def test_marking_an_end_nobody_can_estimate_unknown_ends_the_task(self):
        self.report(self.tester, cannot_estimate=True)

        self.booking.with_user(self.head.user_id).action_mark_overrun_unknown()

        self.assertEqual(self.review_tasks().status, "done")

    @freeze_time(LATE)
    def test_a_measurement_that_ends_before_the_review_cancels_the_task(self):
        self.report(self.tester, MONDAY + timedelta(hours=3))

        self.booking.with_user(self.tester.user_id).action_done()

        self.assertEqual(self.review_tasks().status, "cancelled")

    @freeze_time(LATE)
    def test_an_end_the_head_sets_needs_no_review(self):
        self.report(self.head, MONDAY + timedelta(hours=3))

        self.assertEqual(self.booking.overrun_state, "extended")
        self.assertFalse(self.review_tasks())

    @freeze_time(LATE)
    def test_an_overrun_already_waiting_gets_its_task_once(self):
        self.booking.sudo()._set({"overrun_state": "awaiting_review", "estimated_end": MONDAY + timedelta(hours=3)})
        self.assertFalse(self.review_tasks())

        self.env[MODEL_MACHINE_BOOKING]._open_missing_review_tasks()
        self.env[MODEL_MACHINE_BOOKING]._open_missing_review_tasks()

        self.assertEqual(len(self.review_tasks()), 1)
