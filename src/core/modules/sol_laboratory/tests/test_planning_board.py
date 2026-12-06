from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_PARAMETER_METHOD,
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE_TEST_ROUTE,
    MODEL_SAMPLE_TYPE,
    MODEL_SUBCONTRACTOR,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

LATER = MONDAY + timedelta(hours=2)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestPlanningBoard(SchedulingCase):
    """The head plans the department's queue on the planning board: books a dropped slot, decides what testers could
    not book and sees the ways out of a test that cannot finish in time. The Lab Head routes a test no department tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id

    def board(self, person):
        return self.env[MODEL_PLANNING_BOARD].with_user(person.user_id)

    def data(self, person, **kwargs) -> dict:
        return self.board(person).get_planning_data(**kwargs)

    def row(self, data, test) -> dict:
        return next(row for row in data["queue"] if row["id"] == test.id)

    def test_the_head_sees_the_queue_as_the_plan_places_it(self):
        self.testing_task(self.test)

        data = self.data(self.head)

        self.assertTrue(data["allowed"])
        self.assertEqual(data["department"]["id"], self.department.id)
        row = self.row(data, self.test)
        booking = self.test.booking_ids
        self.assertEqual(row["stage"], "planned")
        self.assertEqual(row["booking_id"], booking.id)
        self.assertEqual(set(row["machine_ids"]), {self.fast.id, self.slow.id})
        self.assertEqual(row["minutes_by_machine"], {str(self.fast.id): 40, str(self.slow.id): 70})
        self.assertEqual(row["suggested_tester_id"], booking.held_person_id.id)
        self.assertTrue(row["suggested_tester_id"])
        self.assertFalse(row["attention"])
        self.assertIn(self.fast.id, [machine["id"] for machine in data["machines"]])
        self.assertIn(self.tester.id, [person["id"] for person in data["people"]])

    def test_a_dropped_slot_opens_book_machine_with_it(self):
        self.testing_task(self.test)
        booking = self.test.booking_ids

        action = self.board(self.head).action_book_slot(
            booking.id, machine_id=self.slow.id, start=fields.Datetime.to_string(LATER)
        )

        self.assertEqual(action["res_model"], MODEL_MACHINE_BOOKING_BOOK)
        self.assertEqual(action["views"], [(False, "form")])
        context = action["context"]
        self.assertEqual(context["default_machine_id"], self.slow.id)
        self.assertEqual(context["default_person_id"], booking.held_person_id.id)
        dialog = self.env[MODEL_MACHINE_BOOKING_BOOK].with_user(self.head.user_id).with_context(**context).create({})
        dialog.action_confirm()
        self.assertEqual(
            (booking.status, booking.machine_id, booking.starts_at, booking.person_id),
            ("scheduled", self.slow, LATER, booking.task_id.assignee_id),
        )

    def test_a_machine_not_linked_to_the_method_refuses_the_drop(self):
        self.testing_task(self.test)
        other = self.env[MODEL_MACHINE].create({"code": "PH-1", "name": "pH meter"})

        with self.assertRaisesRegex(UserError, "not linked"):
            self.board(self.head).action_book_slot(self.test.booking_ids.id, machine_id=other.id)

    def test_a_feasible_slot_is_reserved_once_the_task_has_a_tester(self):
        self.testing_task(self.test, self.tester)

        booking = self.test.booking_ids.filtered(lambda item: item.status != "cancelled")
        self.assertEqual((booking.status, booking.person_id), ("scheduled", self.tester))
        self.assertEqual(self.row(self.data(self.head), self.test)["stage"], "scheduled")

    def test_the_task_shows_the_slot_and_machine_its_booking_reserved(self):
        task = self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids.filtered(lambda item: item.status == "scheduled")

        mine = task.with_user(self.tester.user_id)
        self.assertEqual(
            (mine.planned_start, mine.planned_end, mine.booked_machine_id),
            (booking.starts_at, booking.ends_at, booking.machine_id),
        )
        self.assertTrue(mine.booked_machine_id)
        self.assertFalse(mine.proposed_start)

    def test_a_tester_books_a_free_slot_directly(self):
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids.filtered(lambda item: item.status == "scheduled")

        booking.with_user(self.tester.user_id)._book(LATER, self.fast)

        self.assertEqual((booking.status, booking.starts_at, booking.booked_by_id), ("scheduled", LATER, self.tester))

    def test_a_slot_the_tester_cannot_reserve_stays_a_request_for_the_head(self):
        self.test.due_date = MONDAY + timedelta(hours=2, minutes=30)
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids.filtered(lambda item: item.status == "scheduled")
        booking.sudo()._set({"status": "proposed"})

        # The slot ends after the due date, so only the head may reserve it.
        booking.with_user(self.tester.user_id)._book(LATER, self.fast)

        self.assertEqual((booking.status, booking.starts_at), ("proposed", LATER))
        self.assertEqual(self.row(self.data(self.head), self.test)["stage"], "to_approve")

    def test_a_tester_keeps_their_slot_while_a_move_waits_for_the_head(self):
        self.test.due_date = MONDAY + timedelta(hours=2, minutes=30)
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids.filtered(lambda item: item.status == "scheduled")
        kept = (booking.starts_at, booking.machine_id)
        preview = (
            self.env[MODEL_MACHINE_BOOKING_BOOK]
            .with_user(self.tester.user_id)
            .get_preview(booking.id, self.fast.id, self.tester.id, fields.Datetime.to_string(LATER))
        )
        self.assertIn("You keep", preview["approval"])

        booking.with_user(self.tester.user_id)._book(LATER, self.fast)

        self.assertEqual((booking.status, booking.starts_at, booking.machine_id), ("scheduled", *kept))
        self.assertEqual((booking.requested_start, booking.requested_machine_id), (LATER, self.fast))
        self.assertEqual(self.row(self.data(self.head), self.test)["stage"], "to_approve")
        # The slot ends after the due date, so the head gives the test more time before approving it.
        with self.assertRaisesRegex(UserError, "before its due date"):
            booking.with_user(self.head.user_id).action_approve_move()
        self.test.sudo().due_date = MONDAY + timedelta(hours=6)
        booking.with_user(self.head.user_id).action_approve_move()
        self.assertEqual((booking.status, booking.starts_at), ("scheduled", LATER))
        self.assertFalse(booking.has_move_request)

    def test_a_refused_move_leaves_the_booking_where_it_was(self):
        self.test.due_date = MONDAY + timedelta(hours=2, minutes=30)
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids.filtered(lambda item: item.status == "scheduled")
        start = booking.starts_at
        booking.with_user(self.tester.user_id)._book(LATER, self.fast)

        booking.with_user(self.head.user_id).action_refuse_move()

        self.assertEqual((booking.status, booking.starts_at), ("scheduled", start))
        self.assertFalse(booking.has_move_request)

    def test_the_task_links_its_request_and_every_booking_attempt(self):
        task = self.testing_task(self.test, self.tester)
        first = self.test.booking_ids.filtered(lambda item: item.status == "scheduled")
        first.with_user(self.tester.user_id)._book(LATER, self.fast)

        self.assertEqual(task.sample_test_id, self.test)
        self.assertEqual(task.test_request_id, self.test.sample_id.request_id)
        self.assertIn(first, task.test_booking_ids)

    def test_the_lab_head_routes_a_test_no_department_tests(self):
        lab_head = self.create_person(
            "Tran Thi Lan", self.department, "lan.tran", permissions=("machine_booking.edit.all",)
        )
        test = self.new_test()
        # On sea water a subcontractor tests lead by default; the department's way applies but is not the default.
        sea = self.env[MODEL_SAMPLE_TYPE].create({"name": "Sea water"})
        subcontractor = self.env[MODEL_SUBCONTRACTOR].create({"name": "Coastal Analytical Services"})
        outside = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": self.method.id, "subcontractor_id": subcontractor.id}
        )
        self.offer(self.parameter, sea, outside)
        self.offer(self.parameter, sea, self.pair)
        test.sample_id.sudo().sample_type_id = sea
        test.sudo().parameter_method_id = False
        # Nor did the customer accept one.
        self.env.cr.execute("UPDATE medilab_sample_test SET accepted_method_id = NULL WHERE id = %s", [test.id])
        test.invalidate_recordset(["accepted_method_id"])

        rows = assert_instance(self.board(lab_head).get_planning_data()["unrouted"], list)

        self.assertIn(test.id, [row["id"] for row in rows])
        route = (
            self.env[MODEL_SAMPLE_TEST_ROUTE]
            .with_user(lab_head.user_id)
            .create({"test_id": test.id, "parameter_method_id": self.pair.id})
        )
        route.action_confirm()
        self.assertEqual(test.sample_id._department_by_test()[test], self.department)
        self.receive(test.sample_id, self.department)
        self.assertEqual(test._testing_task().department_id, self.department)

    def test_only_the_lab_head_routes_a_test(self):
        with self.assertRaises(AccessError):
            self.board(self.head).action_route_test(self.test.id)

    def test_a_test_without_a_slot_shows_its_ways_out(self):
        test = self.new_test(due_date=MONDAY + timedelta(minutes=20))
        self.testing_task(test, self.tester)

        row = self.row(self.data(self.head), test)

        self.assertEqual(row["stage"], "no_slot")
        self.assertIn(row["attention"], ("no_slot", "tester_not_free"))
        self.assertIn("due_date", row["ways_out"])
        self.assertIn("book", row["ways_out"])
        action = assert_instance(self.board(self.head).action_way_out(test.id, "due_date"), dict)
        self.assertEqual(action["context"]["default_sample_test_id"], test.id)

    def test_a_way_out_the_head_may_not_take_is_refused(self):
        test = self.new_test(due_date=MONDAY + timedelta(minutes=20))
        self.testing_task(test, self.tester)

        with self.assertRaisesRegex(UserError, "not open"):
            self.board(self.head).action_way_out(test.id, "outsource")

    def test_a_tester_has_no_planning_board(self):
        self.assertEqual(self.data(self.tester), {"allowed": False})

    def test_the_head_cannot_plan_another_department(self):
        other = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})

        with self.assertRaises(AccessError):
            self.data(self.head, department_id=other.id)
