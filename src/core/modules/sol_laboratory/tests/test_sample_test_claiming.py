from freezegun import freeze_time

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_RECEIVED_TRIGGER, TESTING_ACTION


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestSampleTestClaiming(SchedulingCase):
    def as_tester(self, person):
        return self.test.with_user(person.user_id)

    def test_a_tester_claims_the_testing_task_from_its_sample_test(self):
        task = self.testing_task(self.test)
        test = self.as_tester(self.tester)
        self.assertEqual((test.can_claim, test.is_mine), (True, False))

        test.action_claim_testing_task()
        self.assertEqual((task.assignee_id, task.status), (self.tester, "assigned"))
        self.env.invalidate_all()
        self.assertEqual((test.can_claim, test.is_mine), (False, True))

    def test_the_worklist_finds_the_tests_to_claim_then_the_claimed_ones(self):
        self.testing_task(self.test)
        tests = self.env[MODEL_SAMPLE_TEST]
        tester_tests, colleague_tests = tests.with_user(self.tester.user_id), tests.with_user(self.other_tester.user_id)
        self.assertIn(self.test, tester_tests.search([("can_claim", "=", True)]))
        self.assertNotIn(self.test, tester_tests.search([("is_mine", "=", True)]))

        self.as_tester(self.tester).action_claim_testing_task()
        self.assertIn(self.test, tester_tests.search([("is_mine", "=", True)]))
        self.assertNotIn(self.test, tester_tests.search([("can_claim", "=", True)]))
        self.assertNotIn(self.test, colleague_tests.search([("is_mine", "=", True)]))

    def test_a_test_claimed_by_someone_else_cannot_be_claimed(self):
        task = self.testing_task(self.test)
        self.as_tester(self.tester).action_claim_testing_task()

        with self.assertRaises(UserError):
            self.as_tester(self.other_tester).action_claim_testing_task()
        self.assertEqual(task.assignee_id, self.tester)

    def test_a_test_without_a_testing_task_cannot_be_claimed(self):
        with self.assertRaises(UserError):
            self.as_tester(self.tester).action_claim_testing_task()

    def test_the_lab_head_claims_a_test_of_any_department_they_are_authorized_for(self):
        lab_head = self.create_person(
            "Nguyen Van Hai", login="hai.nguyen", permissions=("sample_test.read.all", "task.read.all", "task.edit.all")
        )
        lab_head.tz = "UTC"
        task = self.testing_task(self.test)
        tests = self.env[MODEL_SAMPLE_TEST].with_user(lab_head.user_id)
        self.assertNotIn(self.test, tests.search([("can_claim", "=", True)]))

        self.authorize(lab_head, self.test.parameter_id)
        self.assertIn(self.test, tests.search([("can_claim", "=", True)]))
        self.as_tester(lab_head).action_claim_testing_task()
        self.assertEqual((task.assignee_id, task.status), (lab_head, "assigned"))

    def test_a_test_with_an_open_testing_task_gets_no_second_one(self):
        task = self.testing_task(self.test)

        for create in (
            lambda: self.test._open_testing_task(self.department),
            lambda: self.env[MODEL_TASK]._create_for_event(
                SAMPLE_RECEIVED_TRIGGER, document=self.test, department=self.department
            ),
        ):
            with self.assertRaisesRegex(ValidationError, "already has an open testing task"):
                create()
        self.assertEqual(self.env[MODEL_TASK]._system_tasks_of(self.test, TESTING_ACTION), task)

    def test_a_second_tester_is_told_the_test_is_already_claimed(self):
        self.testing_task(self.test)
        self.as_tester(self.tester).action_claim_testing_task()

        with self.assertRaisesRegex(UserError, "already claimed"):
            self.as_tester(self.other_tester).action_claim_testing_task()

    def test_a_finished_testing_task_lets_the_test_open_the_next_one(self):
        task = self.testing_task(self.test)
        self.env[MODEL_TASK]._close_for_document(self.test, TESTING_ACTION)

        retest = self.test._open_testing_task(self.department)
        self.assertNotEqual(retest, task)
        self.assertEqual(self.test._testing_task(), retest)
