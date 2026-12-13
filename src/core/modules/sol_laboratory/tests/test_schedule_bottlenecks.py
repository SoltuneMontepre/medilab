from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY, calibrated
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LOCATION,
    MODEL_LOCATION_UNAVAILABILITY,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_MACHINE_SERVICE,
    MODEL_OVERTIME,
    MODEL_PLANNING_BOARD,
    MODEL_TESTING_METHOD_STEP,
)

# The urgent test is due at 9:00 on Monday; AAS 1 takes it in 40 minutes, a 45-minute slot.
DUE = MONDAY + timedelta(hours=1)
EVENING = MONDAY.replace(hour=17)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestScheduleBottlenecks(ScheduleInvariantsCase):
    """AAS 2 is under repair, so AAS 1 alone runs lead. The Lab Head plans every department and records machines and
    OverTime; the head of department plans their own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slow.status = "under_repair"
        cls.department.manager_id = cls.head.employee_id
        cls.lab_head = cls.create_person(
            "Tran Thi Lan",
            cls.department,
            "lan.tran",
            permissions=(
                "sample_test.read.all",
                "task.read.all",
                "task.edit.all",
                "machine_booking.read.all",
                "machine_booking.create.all",
                "machine_booking.edit.all",
                "overtime.read.all",
                "overtime.create.all",
                "machine.create.all",
            ),
        )

    def urgent_test(self, due=DUE, assignee=None):
        test = self.new_test(due)
        test.sudo().write({"marked_urgent": True, "urgent_reason": "Outbreak investigation"})
        self.testing_task(test, assignee)
        return test

    def busy(self, people, start, end):
        """Bookings of other tests that hold the people from start to end."""
        for person in people:
            blocker = self.env[MODEL_MACHINE_BOOKING].create({"sample_test_id": self.new_test().id})
            blocker._set({"status": "scheduled", "person_id": person.id, "starts_at": start, "ends_at": end})

    def board(self, person):
        return self.env[MODEL_PLANNING_BOARD].with_user(person.user_id)

    def row(self, person, test) -> dict:
        data = self.board(person).get_planning_data(department_id=self.department.id)
        return next(row for row in data["queue"] if row["id"] == test.id)

    def assert_placed(self, test):
        booking = test.booking_ids.filtered(lambda item: item.status in ("proposed", "scheduled"))
        self.assertTrue(booking.starts_at)
        self.assertLessEqual(booking.ends_at, test.due_date)
        self.assertEqual(
            (test.at_risk, test.outsourcing_suggested, test.tester_not_free, test.schedule_bottleneck),
            (False, False, False, False),
        )
        return booking

    # Bottlenecks

    def test_a_test_with_a_slot_in_time_has_no_bottleneck(self):
        test = self.urgent_test()

        self.assert_placed(test)

    def test_a_full_machine_is_the_bottleneck(self):
        self.occupy(self.fast, MONDAY, MONDAY + timedelta(hours=2))

        test = self.urgent_test()

        self.assertTrue(test.outsourcing_suggested)
        self.assertEqual(test.schedule_bottleneck, "machine_capacity_full")

    def test_no_machine_fit_to_use_is_the_bottleneck(self):
        self.fast.status = "under_repair"

        test = self.urgent_test()

        self.assertEqual(test.schedule_bottleneck, "no_usable_machine")

    def test_a_room_of_its_steps_taken_is_the_bottleneck(self):
        room = self.env[MODEL_LOCATION].create({"code": "A-WP9", "name": "Water point", "is_bookable": True})
        self.env[MODEL_TESTING_METHOD_STEP].create(
            {
                "method_id": self.method.id,
                "sequence": 1,
                "duration_minutes": 15,
                "instruction": "Make the standards up to volume.",
                "location_id": room.id,
            }
        )
        self.env[MODEL_LOCATION_UNAVAILABILITY].create(
            {"location_id": room.id, "starts_at": MONDAY, "ends_at": DUE, "reason": "The water point is serviced."}
        )

        test = self.urgent_test()

        self.assertEqual(test.schedule_bottleneck, "room_unavailable")

    def test_testers_without_working_time_are_the_bottleneck(self):
        self.busy(self.tester | self.other_tester | self.head, MONDAY, DUE)

        test = self.urgent_test()

        self.assertTrue(test.outsourcing_suggested)
        self.assertEqual(test.schedule_bottleneck, "tester_hours_full")

    def test_an_assignee_who_is_not_free_is_the_bottleneck(self):
        self.busy(self.tester, MONDAY, DUE)

        test = self.urgent_test(assignee=self.tester)

        self.assertTrue(test.tester_not_free)
        self.assertEqual(test.schedule_bottleneck, "tester_hours_full")

    # Ways out

    def test_the_lab_head_has_every_way_out_of_a_full_machine(self):
        self.occupy(self.fast, MONDAY, MONDAY + timedelta(hours=2))
        test = self.urgent_test()

        row = self.row(self.lab_head, test)

        self.assertEqual(row["bottleneck"], "machine_capacity_full")
        self.assertLessEqual({"overtime", "add_machine", "preempt"}, set(row["ways_out"]))
        board = self.board(self.lab_head)
        overtime = board.action_way_out(test.id, "overtime")
        self.assertEqual((overtime["res_model"], overtime["target"]), (MODEL_OVERTIME, "new"))
        # The test has no tester yet: OverTime is planned for one authorized for its parameter.
        self.assertIn(overtime["context"]["default_person_id"], (self.tester | self.other_tester | self.head).ids)
        preempt = board.action_way_out(test.id, "preempt")
        self.assertEqual(
            {key: preempt[key] for key in ("type", "res_model", "view_mode", "target", "context")},
            {
                "type": "ir.actions.act_window",
                "res_model": "medilab.machine.booking.preempt",
                "view_mode": "form",
                "target": "new",
                "context": {"default_priority_test_id": test.id},
            },
        )
        machines = board.action_way_out(test.id, "add_machine")
        self.assertEqual(machines["res_model"], MODEL_MACHINE)
        self.assertEqual(self.env[MODEL_MACHINE].search(machines["domain"]), self.fast | self.slow)
        [(_command, _id, line)] = machines["context"]["default_method_ids"]
        self.assertEqual(line, {"method_id": self.method.id, "duration_minutes": 40})

    def test_only_the_lab_head_preempts_a_booking(self):
        self.occupy(self.fast, MONDAY, MONDAY + timedelta(hours=2))
        test = self.urgent_test()

        row = self.row(self.head, test)

        self.assertNotIn("preempt", row["ways_out"])
        self.assertNotIn("add_machine", row["ways_out"])
        with self.assertRaisesRegex(UserError, "not open"):
            self.board(self.head).action_way_out(test.id, "preempt")

    @freeze_time(EVENING)
    def test_overtime_planned_from_the_board_places_the_urgent_test(self):
        test = self.urgent_test(due=EVENING + timedelta(hours=3))
        self.assertEqual(test.schedule_bottleneck, "tester_hours_full")
        self.assertIn("overtime", self.row(self.lab_head, test)["ways_out"])

        action = self.board(self.lab_head).action_way_out(test.id, "overtime")
        self.env[MODEL_OVERTIME].with_user(self.lab_head.user_id).with_context(**action["context"]).create(
            {"starts_at": EVENING, "ends_at": EVENING + timedelta(hours=3), "reason": "Outbreak samples tonight."}
        )

        booking = self.assert_placed(test)
        self.assertEqual(booking.starts_at, EVENING)

    # Recalculation when machines change

    def spy_plans(self):
        """Patch the plan's recalculation to record the departments it recalculates."""
        booking_class = type(self.env[MODEL_MACHINE_BOOKING])
        original = booking_class._plan
        departments = []

        def recorded(model, recalculated):
            departments.append(recalculated)
            return original(model, recalculated)

        return patch.object(booking_class, "_plan", recorded), departments

    def test_a_new_calibrated_machine_takes_the_waiting_urgent_test(self):
        self.fast.status = "under_repair"
        test = self.urgent_test(assignee=self.tester)
        self.assertTrue(test.at_risk and test.outsourcing_suggested)
        # A booking of another department that the machine's methods do not concern.
        self.env[MODEL_MACHINE_BOOKING].create(
            {"sample_test_id": self.new_test().id, "department_id": self.microbiology.id}
        )
        spy, departments = self.spy_plans()

        with spy:
            machine = self.env[MODEL_MACHINE].create(
                calibrated(
                    {
                        "code": "AAS-3",
                        "name": "AAS 3",
                        "method_ids": [Command.create({"method_id": self.method.id, "duration_minutes": 40})],
                    }
                )
            )

        booking = self.assert_placed(test)
        self.assertEqual((booking.status, booking.machine_id), ("scheduled", machine))
        self.assertEqual(
            {department.id for recalculated in departments for department in recalculated}, {self.department.id}
        )

    def test_linking_a_calibrated_machine_to_the_method_takes_the_waiting_test(self):
        self.fast.status = "under_repair"
        machine = self.env[MODEL_MACHINE].create(calibrated({"code": "AAS-3", "name": "AAS 3"}))
        test = self.urgent_test(assignee=self.tester)
        self.assertEqual(test.schedule_bottleneck, "no_usable_machine")

        self.env[MODEL_MACHINE_METHOD].create(
            {"machine_id": machine.id, "method_id": self.method.id, "duration_minutes": 40}
        )

        self.assertEqual(self.assert_placed(test).machine_id, machine)

    def test_recording_a_valid_calibration_takes_the_waiting_test(self):
        self.fast.status = "under_repair"
        machine = self.env[MODEL_MACHINE].create(
            {
                "code": "AAS-3",
                "name": "AAS 3",
                "method_ids": [Command.create({"method_id": self.method.id, "duration_minutes": 40})],
            }
        )
        test = self.urgent_test(assignee=self.tester)
        self.assertEqual(test.schedule_bottleneck, "no_usable_machine")

        self.env[MODEL_MACHINE_SERVICE].create(
            {
                "machine_id": machine.id,
                "kind": "calibration",
                "service_date": "2026-10-01",
                "next_due_date": "2027-10-01",
            }
        )

        self.assertEqual(self.assert_placed(test).machine_id, machine)

    @freeze_time(MONDAY - timedelta(hours=1))
    def test_a_larger_capacity_lets_the_waiting_test_join_the_run(self):
        first = self.new_test(MONDAY + timedelta(hours=2))
        self.testing_task(first, self.other_tester)
        run = first.booking_ids.filtered(lambda item: item.status == "scheduled")
        self.assertEqual((run.machine_id, run.starts_at), (self.fast, MONDAY))
        test = self.new_test(MONDAY + timedelta(minutes=50))
        self.testing_task(test, self.tester)
        self.assertTrue(test.outsourcing_suggested)

        self.env[MODEL_MACHINE_METHOD].search([("machine_id", "=", self.fast.id)]).capacity = 2

        self.assertEqual(self.assert_placed(test).starts_at, MONDAY)
