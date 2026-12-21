from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .dispatch_case import DISPATCH_PERMISSIONS, DispatchCase
from .result_case import RESULT_PERMISSIONS
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE_TEST_OUTSOURCE,
    MODEL_SAMPLE_TEST_ROUTE,
    MODEL_SAMPLE_TYPE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

REASON = "The AAS is under repair and the customer needs the lead result before an inspection."
NOT_IN_LABORATORY = "only once its sample has reached the laboratory"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOutsourcedResultApproval(DispatchCase):
    """Lead tests the Lab Head sends to Northern once the laboratory received their samples, before any department
    received them, so they never had a testing task. The head of the department of the way the customer accepted, of the
    default in-house way or of the way the Lab Head routed the test to approves the result Northern enters on the portal;
    with none of them, the Lab Head does. River water is tested for lead by Northern by default, and by the department
    only when the Lab Head routes it there."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        head_level = cls.signing_chain().level_ids.sorted("sequence")[-1]
        cls.department.manager_id = cls.head.employee_id
        cls.head.user_id.notification_type = "inbox"
        cls.lab_head = cls.create_person(
            "Tran Van Giam",
            login="giam.tran",
            permissions=(
                "test_request.read.all",
                "sample.read.all",
                "sample_test.read.all",
                "sample_test.edit.all",
                "task.read.all",
                "task.edit.all",
                "machine_booking.read.all",
                "machine_booking.create.all",
                "machine_booking.edit.all",
                *DISPATCH_PERMISSIONS,
                *RESULT_PERMISSIONS,
            ),
            roles=head_level.role_id,
        )
        cls.lab_head.tz = "UTC"
        cls.microbiology_head = cls.create_person(
            "Vo Thi Hoa",
            cls.microbiology,
            "hoa.vo",
            permissions=("sample_test.read.all", "sample_test.edit.all", *DISPATCH_PERMISSIONS, *RESULT_PERMISSIONS),
            roles=head_level.role_id,
        )
        cls.river_water = cls.env[MODEL_SAMPLE_TYPE].create({"name": "River water"})
        cls.offer(cls.parameter, cls.river_water, cls.northern_way)
        cls.offer(cls.parameter, cls.river_water, cls.pair)

    def sent_test(self, accepted=None, sample_type=None, sample_status="received"):
        """A lead test of a new request, accepted on the way when one is given, whose sample is in the status; no
        department received it."""
        accepted_values = {"parameter_method_id": accepted.id, "accepted_method_id": accepted.id} if accepted else {}
        request = self.env[MODEL_TEST_REQUEST].create(
            {
                "customer_id": self.customer.id,
                "committed_date": "2026-10-20",
                "status": "sample_received",
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": "Red River water",
                            "sample_type_id": (sample_type or self.sample_type).id,
                            "physical_state": "liquid",
                            "status": sample_status,
                            "test_ids": [Command.create({"parameter_id": self.parameter.id, **accepted_values})],
                        }
                    )
                ],
            }
        )
        test = request.sample_ids.test_ids
        self.assertFalse(test._tested_by())
        return test

    def outsource_now(self, test, person=None):
        return self.as_person(test, person or self.lab_head)._outsource_now(self.northern_way, REASON)

    def portal_result(self, test, dispatch):
        """The result Northern enters on the portal once it received the dispatch, which waits for approval."""
        self.receive_dispatch(dispatch)
        dispatches = self.env[MODEL_SUBCONTRACT_DISPATCH].with_user(self.northern_user)
        result = dispatches._portal_dispatches(self.northern_user, dispatch.id)._portal_enter_result(
            test.id, "0,004", ""
        )
        self.assertEqual(result.status, "requested")
        return result

    def assert_signers(self, result, signers, others):
        for person in signers:
            self.assertTrue(self.as_person(result, person).approval_can_sign, person.name)
        for person in others:
            self.assertFalse(self.as_person(result, person).approval_can_sign, person.name)

    def test_a_test_sent_before_its_department_received_the_sample_is_approved_by_the_department_of_its_accepted_way(
        self,
    ):
        test = self.sent_test(accepted=self.pair)

        self.assertEqual(test._testing_department(), self.department)
        self.assertTrue(self.as_person(test, self.lab_head).can_outsource)
        dispatch = self.outsource_now(test)
        self.assertEqual(test.status, "outsourced")
        self.assertIn(self.head.user_id.partner_id, dispatch.sudo()._heads())
        result = self.portal_result(test, dispatch)

        self.assertEqual(result._approval_department(), self.department)
        self.assert_signers(result, self.head, self.microbiology_head)
        sent_notice = self.env["mail.message"].search(
            [
                ("model", "=", result._name),
                ("res_id", "=", result.id),
                ("subtype_id", "=", self.env.ref("sol_laboratory.event_test_result_sent").id),
            ]
        )
        self.assertEqual(sent_notice.notification_ids.res_partner_id, self.head.user_id.partner_id)
        self.assertIn(result.id, self.as_person(self.env[MODEL_TASK], self.head)._dashboard_approvals()["results"])
        self.assertIn(result, self.as_person(self.env[MODEL_TEST_RESULT], self.head)._mobile_waiting())
        self.assertNotIn(result, self.as_person(self.env[MODEL_TEST_RESULT], self.microbiology_head)._mobile_waiting())
        with self.assertRaisesRegex(UserError, "department that did the work"):
            self.as_person(result, self.microbiology_head).action_sign()
        self.approve(result)
        self.assertEqual(result.status, "approved")
        self.assertEqual(test.status, "approved")

    def test_the_default_in_house_way_gives_the_department_when_the_customer_accepted_a_subcontracted_way(self):
        test = self.sent_test(accepted=self.northern_way)

        self.assertEqual(test._testing_department(), self.department)
        result = self.portal_result(test, self.outsource_now(test))

        self.assertEqual(result._approval_department(), self.department)
        self.assert_signers(result, self.head, self.microbiology_head)

    def test_the_way_the_lab_head_routed_the_test_to_gives_the_department(self):
        test = self.sent_test(sample_type=self.river_water)
        self.assertFalse(test._testing_department())

        self.as_person(self.env[MODEL_SAMPLE_TEST_ROUTE], self.lab_head).create(
            {"test_id": test.id, "parameter_method_id": self.pair.id}
        ).action_confirm()
        result = self.enter(self.lab_head, test)

        self.assertEqual(test._testing_department(), self.department)
        self.assertEqual(result._approval_department(), self.department)

    def test_the_lab_head_approves_the_result_of_a_test_no_department_tests(self):
        test = self.sent_test(accepted=self.northern_way, sample_type=self.river_water)

        self.assertFalse(test._testing_department())
        result = self.portal_result(test, self.outsource_now(test))

        self.assertFalse(result._approval_department())
        self.assert_signers(result, self.lab_head, self.head | self.microbiology_head)
        self.as_person(result, self.lab_head).action_sign()
        self.assertEqual(result.status, "approved")

    def test_a_test_its_department_received_is_still_approved_by_the_department_of_its_testing_task(self):
        self.assertEqual(self.test._tested_by(), self.department)

        result = self.portal_result(self.test, self.outsource())

        self.assertEqual(self.test._testing_department(), self.department)
        self.assertEqual(result._approval_department(), self.department)
        self.assertFalse(self.as_person(self.test, self.microbiology_head).tested_by_my_department)
        self.assertFalse(self.as_person(self.test, self.microbiology_head).can_outsource)
        self.assert_signers(result, self.head, self.microbiology_head)

    def test_outsourcing_waits_until_the_laboratory_holds_the_sample(self):
        for status in ("expected", "collecting", "on_hold"):
            test = self.sent_test(accepted=self.pair, sample_status=status)
            for person in (self.lab_head, self.head):
                with self.subTest(status=status, person=person.name):
                    self.assertTrue(self.as_person(test, person).tested_by_my_department)
                    self.assertFalse(self.as_person(test, person).can_outsource)
                    with self.assertRaisesRegex(UserError, NOT_IN_LABORATORY):
                        self.outsource_now(test, person)
                    wizard = self.as_person(self.env[MODEL_SAMPLE_TEST_OUTSOURCE], person).create(
                        {"sample_test_id": test.id, "parameter_method_id": self.northern_way.id, "reason": REASON}
                    )
                    with self.assertRaisesRegex(UserError, NOT_IN_LABORATORY):
                        wizard.action_outsource()
            test.outsourcing_suggested = True
            with self.assertRaisesRegex(UserError, NOT_IN_LABORATORY):
                self.as_person(test, self.head)._accept_outsourcing(self.northern_way)
            self.assertEqual(test.status, "waiting")
            self.assertFalse(test.dispatch_ids)

        test.sample_id.status = "received"
        self.assertTrue(self.as_person(test, self.lab_head).can_outsource)
        self.assertTrue(self.as_person(test, self.head).can_outsource)
        self.as_person(test, self.head)._accept_outsourcing(self.northern_way)
        self.assertEqual(test.status, "outsourced")

    def test_the_planning_board_offers_outsourcing_only_while_the_laboratory_holds_the_sample(self):
        test = self.new_test(due_date=MONDAY + timedelta(minutes=20))
        self.testing_task(test, self.tester)
        board = self.env[MODEL_PLANNING_BOARD].with_user(self.lab_head.user_id)

        test.sample_id.status = "on_hold"
        self.assertFalse(self.as_person(test, self.lab_head).can_outsource)
        with self.assertRaisesRegex(UserError, "not open"):
            board.action_way_out(test.id, "outsource")

        test.sample_id.status = "in_department"
        action = assert_instance(board.action_way_out(test.id, "outsource"), dict)
        self.assertEqual(action["res_model"], MODEL_SAMPLE_TEST_OUTSOURCE)

    def review_task(self, result):
        return self.env[MODEL_TASK].search([("document_model", "=", result._name), ("document_id", "=", result.id)])

    def test_the_head_who_outsourced_a_test_is_given_its_review(self):
        test = self.sent_test(accepted=self.pair)

        result = self.portal_result(test, self.outsource_now(test, self.head))

        self.assertEqual((test.outsourced_by_id, test.outsourced_by_department_id), (self.head, self.department))
        task = self.review_task(result)
        self.assertEqual((task.department_id, task.assignee_id, task.status), (self.department, self.head, "assigned"))

    def test_a_test_the_lab_head_outsourced_waits_for_its_department_to_review(self):
        test = self.sent_test(accepted=self.pair)

        result = self.portal_result(test, self.outsource_now(test))

        self.assertEqual(test.outsourced_by_id, self.lab_head)
        self.assertFalse(test.outsourced_by_department_id)
        task = self.review_task(result)
        self.assertEqual((task.department_id, task.status), (self.department, "open"))
        self.assertFalse(task.assignee_id)

    def test_the_lab_head_who_outsourced_a_test_no_department_tests_is_given_its_review(self):
        test = self.sent_test(accepted=self.northern_way, sample_type=self.river_water)

        result = self.portal_result(test, self.outsource_now(test))

        self.assertEqual(self.review_task(result).assignee_id, self.lab_head)
