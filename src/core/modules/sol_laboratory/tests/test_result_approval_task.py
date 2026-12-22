from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_LEVEL,
    MODEL_MAIL_MESSAGE,
    MODEL_TASK,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_QUEUED
from odoo.addons.sol_laboratory.constants.tasks import APPROVE_ACTION

REJECTION = "The blank read above the limit of detection."


def approval_tasks(env, result):
    """The approval tasks of the result, oldest first."""
    return env[MODEL_TASK].search(
        [("document_model", "=", result._name), ("document_id", "=", result.id), ("action", "=", APPROVE_ACTION)],
        order="id",
    )


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestResultApprovalTask(ResultCase):
    """The head of the department is its manager and approves the results its testers send."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id

    def test_sending_a_result_gives_the_head_of_its_department_an_approval_task_due_a_day_later(self):
        result = self.enter()

        self.send(result)

        task = approval_tasks(self.env, result)
        self.assertEqual(task.type_id, self.env.ref("sol_laboratory.task_type_result_approval"))
        self.assertEqual((task.department_id, task.assignee_id, task.status), (self.department, self.head, "assigned"))
        self.assertEqual(task.deadline, MONDAY + timedelta(hours=24))
        self.assertEqual(task.name, f"Approve {self.parameter.name} result of {self.sample.code}")
        queued = self.env[MODEL_MAIL_MESSAGE].search(
            [("model", "=", MODEL_TASK), ("res_id", "=", task.id), ("subtype_id.code", "=", EVENT_TASK_QUEUED)]
        )
        self.assertFalse(queued)

    def test_a_department_without_a_head_queues_the_task_for_whoever_approves_it(self):
        self.department.manager_id = False
        result = self.enter()
        self.send(result)
        task = approval_tasks(self.env, result)
        self.assertEqual((task.department_id, task.status), (self.department, "open"))
        self.assertFalse(task.assignee_id)

        self.approve(result)

        self.assertEqual((task.status, task.assignee_id), ("done", self.head))

    def test_approving_or_rejecting_the_result_finishes_its_task(self):
        arsenic = self.add_test()
        approved = self.enter()
        self.send(approved)
        rejected = self.enter(test=arsenic)
        self.send(rejected)

        self.approve(approved)
        self.as_person(rejected, self.head).action_reject(REJECTION)

        for result in (approved, rejected):
            task = approval_tasks(self.env, result)
            self.assertEqual((task.status, task.assignee_id), ("done", self.head), result.status)
            self.assertTrue(task.done_at)

    def test_withdrawing_a_sent_result_cancels_its_task_and_sending_it_again_opens_another(self):
        result = self.enter()
        self.send(result)

        self.as_person(result, self.tester).action_withdraw()

        self.assertEqual(approval_tasks(self.env, result).mapped("status"), ["cancelled"])
        self.send(result)
        self.assertEqual(approval_tasks(self.env, result).mapped("status"), ["cancelled", "assigned"])

    def test_a_middle_level_signature_leaves_the_task_with_the_head_until_they_approve(self):
        tester_level = self.signing_chain().level_ids.sorted("sequence")[0]
        self.env[MODEL_APPROVAL_LEVEL].create(
            {
                "chain_id": tester_level.chain_id.id,
                "sequence": 15,
                "name": "Checker",
                "role_id": tester_level.role_id.id,
            }
        )
        result = self.enter()
        self.send(result)
        task = approval_tasks(self.env, result)

        self.as_person(result, self.other_tester).action_sign()

        self.assertEqual((result.status, task.assignee_id, task.status), ("requested", self.head, "assigned"))
        self.approve(result)
        self.assertEqual((result.status, task.status), ("approved", "done"))
        self.assertEqual(approval_tasks(self.env, result), task)

    def test_the_lab_heads_report_rejection_gives_the_head_the_result_to_approve_again(self):
        result = self.enter()
        self.send(result)
        self.approve(result)

        result._send_back("Check the lead digestion blank.")

        tasks = approval_tasks(self.env, result)
        self.assertEqual(tasks.mapped("status"), ["done", "assigned"])
        self.assertEqual(tasks[-1].assignee_id, self.head)

    def test_each_result_waiting_for_approval_without_a_task_gets_one_once(self):
        arsenic = self.add_test()
        approved = self.enter(test=arsenic)
        self.send(approved)
        self.approve(approved)
        # Sent before results tested in the laboratory had approval tasks.
        with patch.object(type(self.env[MODEL_TEST_RESULT]), "_open_approval_task"):
            waiting = self.enter()
            self.send(waiting)
        self.assertFalse(approval_tasks(self.env, waiting))

        self.env[MODEL_TEST_RESULT]._open_missing_approval_tasks()
        self.env[MODEL_TEST_RESULT]._open_missing_approval_tasks()

        task = approval_tasks(self.env, waiting)
        self.assertEqual((len(task), task.assignee_id, task.status), (1, self.head, "assigned"))
        self.assertEqual(approval_tasks(self.env, approved).mapped("status"), ["done"])


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOutsourcedResultApprovalTask(DispatchCase):
    """The head outsources the lead test to Northern, and the tester enters the result Northern reports."""

    def sent_result(self):
        self.receive_dispatch(self.outsource())
        result = self.enter()
        self.send(result)
        task = approval_tasks(self.env, result)
        self.assertEqual(task.type_id, self.env.ref("sol_laboratory.task_type_outsourced_result"))
        self.assertEqual(task.assignee_id, self.head)
        return result, task

    def test_withdrawing_an_outsourced_result_cancels_its_approval_task(self):
        result, task = self.sent_result()

        self.as_person(result, self.tester).action_withdraw()

        self.assertEqual((result.status, task.status), ("none", "cancelled"))

    def test_cancelling_the_sample_of_an_outsourced_result_cancels_its_approval_task(self):
        result, task = self.sent_result()

        self.sample._cancel()

        self.assertEqual((self.test.status, task.status), ("cancelled", "cancelled"))
        self.env[MODEL_TEST_RESULT]._open_missing_approval_tasks()
        self.assertEqual(approval_tasks(self.env, result), task)
