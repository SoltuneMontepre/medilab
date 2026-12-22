from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.constants.tasks import ASSESS_INTERRUPTION_ACTION

ASSESSMENT_TYPE = "sol_laboratory.task_type_interruption_assessment"
REASON = "The customer withdrew the parameter."


# A booking at the start of the working day must not start at the frozen time, or nobody could join it.
@freeze_time(MONDAY - timedelta(minutes=5))
@tagged("post_install", "-at_install")
class TestInterruptionAssessmentTask(PlanProposesOnly, ResultCase):
    """AAS 1 breaks down while it measures the tester's lead test; the head of the department assesses the
    interrupted result in a task."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id

    def fail_during_measurement(self):
        """Start the tester's lead test on AAS 1, then put AAS 1 under repair, and return the interrupted result."""
        booking = self.schedule(self.test, self.tester)
        self.as_person(booking, self.tester).action_start()
        self.fast.status = "under_repair"
        return self.test.result_ids

    def assessment_tasks(self, result):
        return self.env[MODEL_TASK].search(
            [
                ("type_id", "=", self.env.ref(ASSESSMENT_TYPE).id),
                ("document_model", "=", MODEL_TEST_RESULT),
                ("document_id", "=", result.id),
            ]
        )

    def test_an_interrupted_result_gives_the_head_a_task_that_the_assessment_ends(self):
        result = self.fail_during_measurement()

        task = self.assessment_tasks(result)
        self.assertEqual(len(task), 1)
        self.assertEqual(
            (task.department_id, task.assignee_id, task.status, task.action),
            (self.department, self.head, "assigned", ASSESS_INTERRUPTION_ACTION),
        )
        self.assertEqual(task.deadline, MONDAY - timedelta(minutes=5) + timedelta(hours=24))
        action = task.with_user(self.head.user_id).action_open_document()
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_TEST_RESULT, result.id))

        self.as_person(result, self.head).action_assess_retest()

        self.assertEqual(task.status, "done")

    def test_cancelling_the_test_cancels_the_assessment(self):
        result = self.fail_during_measurement()

        self.as_person(self.test, self.head).action_cancel(REASON)

        self.assertEqual(self.assessment_tasks(result).status, "cancelled")

    def test_an_interrupted_result_already_waiting_gets_its_task_once(self):
        result = self.fail_during_measurement()
        self.assessment_tasks(result).unlink()

        self.env[MODEL_TEST_RESULT]._open_missing_assessment_tasks()
        self.env[MODEL_TEST_RESULT]._open_missing_assessment_tasks()

        self.assertEqual(len(self.assessment_tasks(result)), 1)
