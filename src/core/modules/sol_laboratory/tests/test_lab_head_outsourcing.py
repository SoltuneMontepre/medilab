from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .dispatch_case import DISPATCH_PERMISSIONS, DispatchCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE_TEST_OUTSOURCE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

REASON = "The AAS is under repair and the customer needs the lead result before an inspection."
OUTSOURCE_BUTTON = 'name="action_open_outsource"'


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestLabHeadOutsourcing(DispatchCase):
    """The lead test has no outsourcing suggestion. The Lab Head, who belongs to no department, outsources it straight
    away from its test request or the planning board, as the head of its department does; testers, Sales and the head of
    another department do not, and a test with a result is not outsourced."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.test.outsourcing_suggested = False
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
            ),
        )
        cls.lab_head.tz = "UTC"
        cls.sales = cls.create_person(
            "Do Thi Giang", login="giang.do", permissions=("test_request.read.all", "sample_test.read.all")
        )
        cls.grant(cls.head, "test_request.read.all")
        cls.grant(cls.tester, "test_request.read.all")

    def request_form(self, person):
        view = self.env.ref("sol_laboratory.view_medilab_test_request_form")
        return self.as_person(self.env[MODEL_TEST_REQUEST], person).get_view(view.id, "form")["arch"]

    def outsource_from_wizard(self, action, person):
        wizard = (
            self.as_person(self.env[MODEL_SAMPLE_TEST_OUTSOURCE], person)
            .with_context(**action["context"])
            .create({"parameter_method_id": self.northern_way.id, "reason": REASON})
        )
        opened = wizard.action_outsource()
        return self.env[MODEL_SUBCONTRACT_DISPATCH].browse(opened["res_id"])

    def test_the_lab_head_outsources_a_test_of_any_department_from_its_test_request(self):
        self.assertFalse(self.lab_head.department_id)
        test = self.as_person(self.request, self.lab_head).test_ids

        self.assertEqual(test, self.test)
        self.assertTrue(test.tested_by_my_department)
        self.assertTrue(test.can_outsource)
        dispatch = self.outsource_from_wizard(test.action_open_outsource(), self.lab_head)

        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual(self.test.emergency_outsource_reason, REASON)
        self.assertEqual(dispatch.status, "draft")
        self.assertEqual(dispatch.sample_test_ids, self.test)

    def test_the_test_request_offers_outsourcing_only_to_people_who_create_dispatches(self):
        self.assertIn(OUTSOURCE_BUTTON, self.request_form(self.head))
        self.assertIn(OUTSOURCE_BUTTON, self.request_form(self.lab_head))
        self.assertNotIn(OUTSOURCE_BUTTON, self.request_form(self.tester))
        self.assertNotIn(OUTSOURCE_BUTTON, self.request_form(self.sales))
        self.assertFalse(self.as_person(self.test, self.tester).can_outsource)
        self.assertFalse(self.as_person(self.test, self.sales).can_outsource)

    def test_a_started_test_is_offered_for_outsourcing_until_its_result_is_entered(self):
        booking = self.schedule(self.test, self.tester)
        self.as_person(booking, self.tester).action_start()

        self.assertEqual(self.test.status, "testing")
        self.assertTrue(self.as_person(self.test, self.lab_head).can_outsource)
        self.assertTrue(self.as_person(self.test, self.head).can_outsource)
        self.enter()
        self.assertFalse(self.as_person(self.test, self.lab_head).can_outsource)
        self.assertFalse(self.as_person(self.test, self.head).can_outsource)

    def test_a_test_with_a_result_is_not_outsourced(self):
        self.enter()
        self.assertFalse(self.as_person(self.test, self.lab_head).can_outsource)
        # A rejected result sends the test back to its tester while the result stays on record.
        self.env.flush_all()
        self.env.cr.execute("UPDATE medilab_sample_test SET status = 'assigned' WHERE id = %s", [self.test.id])
        self.test.invalidate_recordset(["status"])

        self.assertFalse(self.as_person(self.test, self.lab_head).can_outsource)
        self.assertFalse(self.as_person(self.test, self.head).can_outsource)
        with self.assertRaisesRegex(UserError, "already has a result"):
            self.as_person(self.test, self.lab_head)._outsource_now(self.northern_way, REASON)
        self.assertEqual(self.test.status, "assigned")

    def test_the_head_of_another_department_is_still_refused(self):
        outsider = self.create_person(
            "Vo Thi Hoa",
            self.microbiology,
            "hoa.vo",
            permissions=("sample_test.read.all", "sample_test.edit.all", *DISPATCH_PERMISSIONS),
        )
        test = self.as_person(self.test, outsider)

        self.assertFalse(test.can_outsource)
        with self.assertRaisesRegex(UserError, "Only the department testing"):
            test._outsource_now(self.northern_way, REASON)
        self.assertEqual(self.test.status, "assigned")

    def test_the_lab_head_outsources_a_test_without_a_slot_from_the_planning_board(self):
        test = self.new_test(due_date=MONDAY + timedelta(minutes=20))
        self.testing_task(test, self.tester)
        board = self.env[MODEL_PLANNING_BOARD].with_user(self.lab_head.user_id)

        data = board.get_planning_data(department_id=self.department.id)
        row = next(row for row in data["queue"] if row["id"] == test.id)

        self.assertTrue(row["attention"])
        self.assertIn("outsource", row["ways_out"])
        action = assert_instance(board.action_way_out(test.id, "outsource"), dict)
        self.assertEqual(action["res_model"], MODEL_SAMPLE_TEST_OUTSOURCE)
        self.assertEqual(action["context"]["default_sample_test_id"], test.id)
        dispatch = self.outsource_from_wizard(action, self.lab_head)
        self.assertEqual(test.status, "outsourced")
        self.assertEqual(dispatch.sample_test_ids, test)
