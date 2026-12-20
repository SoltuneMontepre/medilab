from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .cross_department_case import CrossDepartmentCase
from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING_PUSH, MODEL_PLAN_REVISION
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestBookingPush(SchedulingCase):
    """AAS 2 is under repair, so AAS 1 runs the day: an urgent test fits in by pushing the rest of its day back."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.grant(cls.head, "plan_revision.read.own_department", "plan_revision_move.read.own_department")
        cls.slow.status = "under_repair"

    def setUp(self):
        super().setUp()
        self.testing_task(self.test, self.tester)
        self.second = self.new_test()
        self.testing_task(self.second, self.other_tester)
        self.first_booking = self.live(self.test)
        self.second_booking = self.live(self.second)
        self.start = assert_instance(self.first_booking.starts_at, datetime)
        self.urgent = self.new_test(due_date=self.start + timedelta(minutes=50))
        self.urgent.sudo().write({"marked_urgent": True, "urgent_reason": "Outbreak"})
        self.testing_task(self.urgent, self.head)

    def live(self, test):
        return test.booking_ids.filtered(lambda booking: booking.status != "cancelled")

    def dialog(self, **values):
        return (
            self.env[MODEL_MACHINE_BOOKING_PUSH]
            .with_user(self.head.user_id)
            .with_context(default_booking_id=self.live(self.urgent).id)
            .create({"machine_id": self.fast.id, "starts_at": self.start, **values})
        )

    def test_the_day_is_pushed_back_just_enough_and_the_urgent_test_takes_its_slot(self):
        self.assertEqual(self.first_booking.machine_id, self.fast)
        self.assertEqual(self.live(self.urgent).status, "proposed")
        dialog = self.dialog()
        self.assertEqual(dialog.shift_minutes, 45)
        self.assertTrue(dialog.feasible)
        first_end = assert_instance(self.first_booking.ends_at, datetime)
        second_start = assert_instance(self.second_booking.starts_at, datetime)

        dialog.action_request()

        urgent = self.live(self.urgent)
        self.assertEqual((urgent.status, urgent.machine_id, urgent.starts_at), ("scheduled", self.fast, self.start))
        self.assertEqual(self.first_booking.starts_at, self.start + timedelta(minutes=45))
        self.assertEqual(self.first_booking.ends_at, first_end + timedelta(minutes=45))
        self.assertEqual(self.second_booking.starts_at, second_start + timedelta(minutes=45))
        revision = self.env[MODEL_PLAN_REVISION].search([("kind", "=", "push_back")])
        self.assertEqual(revision.status, "applied")

    def test_the_dialog_offers_only_the_machines_in_use(self):
        self.assertEqual(self.dialog().available_machine_ids, self.fast)

    def test_a_push_back_that_would_make_a_booking_late_asks_nothing(self):
        self.second.due_date = assert_instance(self.second_booking.ends_at, datetime) + timedelta(minutes=10)
        dialog = self.dialog()

        self.assertFalse(dialog.feasible)
        self.assertIn(self.second_booking.display_name, assert_instance(dialog.preview, str))
        with self.assertRaises(UserError):
            dialog.action_request()
        self.assertFalse(self.env[MODEL_PLAN_REVISION].search([("kind", "=", "push_back")]))

    def test_too_short_a_push_back_leaves_the_urgent_test_without_room(self):
        dialog = self.dialog(shift_minutes=15)

        self.assertFalse(dialog.feasible)
        self.assertIn(self.live(self.urgent).display_name, assert_instance(dialog.preview, str))

    def test_only_urgent_work_pushes_back_the_day(self):
        self.urgent.sudo().marked_urgent = False

        with self.assertRaisesRegex(UserError, "Only urgent work"):
            self.dialog().action_request()


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestBookingPushAcrossDepartments(CrossDepartmentCase):
    """A Microbiology test also runs on AAS 1 later in the day, so pushing the day back moves it too, and waits for
    the head of Microbiology."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.microbiology.manager_id = cls.microbiology_head.employee_id
        reading = ("plan_revision.read.own_department", "plan_revision_move.read.own_department")
        cls.grant(cls.head, *reading)
        cls.grant(cls.microbiology_head, *reading)
        cls.slow.status = "under_repair"

    def live(self, test):
        return test.booking_ids.filtered(lambda booking: booking.status != "cancelled")

    def test_the_other_head_allows_the_push_back_before_anything_moves(self):
        self.testing_task(self.test, self.tester)
        first = self.live(self.test)
        start = assert_instance(first.starts_at, datetime)
        first_end = assert_instance(first.ends_at, datetime)
        other = self.new_test(way=self.microbiology_way)
        self.authorize(self.microbiology_head, self.parameter)
        self.testing_task(other, self.microbiology_head, department=self.microbiology)
        theirs = self.live(other)
        theirs._set(
            {
                "status": "scheduled",
                "machine_id": self.fast.id,
                "method_id": first.method_id.id,
                "starts_at": first_end,
                "ends_at": first_end + (first_end - start),
            }
        )
        their_start = assert_instance(theirs.starts_at, datetime)
        urgent = self.new_test(due_date=start + timedelta(minutes=50))
        urgent.sudo().write({"marked_urgent": True, "urgent_reason": "Outbreak"})
        self.testing_task(urgent, self.head)
        dialog = (
            self.env[MODEL_MACHINE_BOOKING_PUSH]
            .with_user(self.head.user_id)
            .with_context(default_booking_id=self.live(urgent).id)
            .create({"machine_id": self.fast.id, "starts_at": start})
        )
        self.assertTrue(dialog.feasible, dialog.preview)

        dialog.action_request()

        revision = self.env[MODEL_PLAN_REVISION].search([("kind", "=", "push_back")])
        self.assertEqual(revision.status, "proposed")
        self.assertEqual((first.starts_at, theirs.starts_at), (start, their_start))
        self.assertEqual(self.live(urgent).status, "proposed")
        revision.with_user(self.microbiology_head.user_id).action_approve()
        self.assertEqual(revision.status, "applied")
        shift = timedelta(minutes=dialog.shift_minutes)
        self.assertEqual((first.starts_at, theirs.starts_at), (start + shift, their_start + shift))
        self.assertEqual((self.live(urgent).status, self.live(urgent).starts_at), ("scheduled", start))
