from datetime import datetime

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TEST_DUE_DATE_CHANGE,
    MODEL_TASK,
    MODEL_TESTING_METHOD,
)

# Friday 16 October 2026 at 10:00 in Vietnam.
FRIDAY = datetime(2026, 10, 16, 3, 0, 0)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestSampleTestLabHead(SchedulingCase):
    """The Lab Head changes sample tests across departments, uses the due date dialog, and opens or assigns a test."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.lab_head = cls.create_person(
            "Tran Van Giam",
            cls.microbiology,
            "giam.tran",
            permissions=(
                "sample_test.read.all",
                "sample_test.edit.all",
                "machine_booking.read.all",
                "machine_booking.create.all",
                "machine_booking.edit.all",
                "task.read.all",
                "task.edit.all",
            ),
        )
        cls.other_dept_editor = cls.create_person(
            "Do Thi Giang",
            cls.microbiology,
            "giang.do",
            permissions=("sample_test.read.all", "sample_test.edit.all"),
        )
        (cls.lab_head | cls.other_dept_editor).tz = "UTC"

        cls.other_method = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 8126:2020", "name": "Lead by ICP-MS", "field_id": cls.testing_field.id}
        )
        cls.same_dept_way = cls.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": cls.parameter.id,
                "method_id": cls.other_method.id,
                "department_id": cls.department.id,
                "turnaround_days": 5,
            }
        )
        cls.offer(cls.parameter, cls.sample_type, way=cls.same_dept_way)

        cls.other_dept_method = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 8126:2021", "name": "Lead by Colorimetry", "field_id": cls.testing_field.id}
        )
        cls.other_dept_way = cls.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": cls.parameter.id,
                "method_id": cls.other_dept_method.id,
                "department_id": cls.microbiology.id,
                "turnaround_days": 5,
            }
        )
        cls.offer(cls.parameter, cls.sample_type, way=cls.other_dept_way)

    def test_lab_head_changes_way_of_testing_within_department_and_replans(self):
        self.testing_task(self.test, self.tester)
        old_bookings = self.test.booking_ids
        self.assertTrue(old_bookings)

        test_as_lab_head = self.test.with_user(self.lab_head.user_id)
        self.assertTrue(test_as_lab_head.is_lab_head)
        self.assertFalse(self.test.with_user(self.tester.user_id).is_lab_head)

        test_as_lab_head.write({"parameter_method_id": self.same_dept_way.id})
        self.assertEqual(self.test.parameter_method_id, self.same_dept_way)
        self.assertTrue(all(booking.status == "cancelled" for booking in old_bookings))
        new_bookings = self.test.booking_ids - old_bookings
        self.assertTrue(new_bookings)
        self.assertEqual(new_bookings.method_id, self.other_method)

        with self.assertRaisesRegex(UserError, "choose a way of testing of that department"):
            test_as_lab_head.write({"parameter_method_id": self.other_dept_way.id})

        test_as_lab_head.write({"quantity": 2})
        self.assertEqual(self.test.quantity, 2)

    def test_lab_head_marks_urgent_changes_due_date_uses_automatic_and_cancels(self):
        self.env.company.tz = "Asia/Ho_Chi_Minh"
        self.testing_task(self.test, self.tester)
        test_as_lab_head = self.test.with_user(self.lab_head.user_id)

        self.assertTrue(test_as_lab_head.can_mark_urgent)
        test_as_lab_head._mark_urgent("Priority customer")
        self.assertTrue(self.test.marked_urgent)
        self.assertEqual(self.test.marked_urgent_by_id, self.lab_head)

        before_due = self.test.due_date
        self.assertTrue(test_as_lab_head.can_change_due_date)
        change_wizard = (
            self.env[MODEL_SAMPLE_TEST_DUE_DATE_CHANGE]
            .with_user(self.lab_head.user_id)
            .create({"sample_test_id": self.test.id, "due_date": FRIDAY, "reason": "Expedite"})
        )
        self.assertEqual(change_wizard.current_due_date, before_due)
        change_wizard.action_change()
        self.assertEqual((self.test.due_date, self.test.due_date_reason), (FRIDAY, "Expedite"))

        auto_wizard = (
            self.env[MODEL_SAMPLE_TEST_DUE_DATE_CHANGE]
            .with_user(self.lab_head.user_id)
            .create(
                {
                    "sample_test_id": self.test.id,
                    "due_date": self.test.automatic_due_date,
                    "use_automatic": True,
                }
            )
        )
        self.assertEqual(auto_wizard.action_use_automatic(), {"type": "ir.actions.act_window_close"})
        self.assertFalse(self.test.due_date_reason)
        self.assertEqual(self.test.due_date, self.test.automatic_due_date)

        with self.assertRaisesRegex(UserError, "Only the Lab Head or the department testing"):
            self.test.with_user(self.other_dept_editor.user_id).action_cancel("Not needed")

        self.assertTrue(test_as_lab_head.can_cancel)
        test_as_lab_head.action_cancel("No longer needed")
        self.assertEqual(self.test.status, "cancelled")

    def test_open_and_assign_actions_on_sample_test(self):
        open_action = self.test.with_user(self.tester.user_id).action_open()
        self.assertEqual(open_action["res_id"], self.test.id)
        self.assertEqual(open_action["view_mode"], "form")
        self.assertEqual(open_action["views"], [(False, "form")])

        test_as_lab_head = self.test.with_user(self.lab_head.user_id)
        self.assertFalse(test_as_lab_head.can_assign)
        with self.assertRaisesRegex(UserError, "has no testing task to assign"):
            test_as_lab_head.action_assign_testing_task()

        task = self.testing_task(self.test)
        test_as_lab_head.invalidate_recordset(["can_assign"])
        self.assertTrue(test_as_lab_head.can_assign)
        self.assertFalse(self.test.with_user(self.tester.user_id).can_assign)

        assign_action = test_as_lab_head.action_assign_testing_task()
        self.assertEqual(assign_action["context"], {"active_model": MODEL_TASK, "active_ids": task.ids})
