from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_BOOK,
)

HOUR = timedelta(hours=1)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestMachineAvailability(PlanProposesOnly, ResultCase):
    """The tester's lead test is booked on AAS 1 on Monday morning."""

    def setUp(self):
        super().setUp()
        self.booking = self.schedule(self.test, self.tester)

    def run_now(self, booking, start, end):
        booking._set({"status": "in_progress", "starts_at": start, "ends_at": end})

    def state(self, machine):
        machine.invalidate_recordset()
        return machine.availability_state

    def test_a_machine_with_nothing_running_is_available_now(self):
        self.assertEqual(self.state(self.slow), "available")
        self.assertEqual(self.slow.next_available_at, MONDAY)

    def test_a_running_booking_makes_the_machine_busy_until_its_end(self):
        self.run_now(self.booking, MONDAY - HOUR, MONDAY + HOUR)

        self.assertEqual(self.state(self.fast), "busy")
        self.assertEqual(self.fast.current_booking_ids, self.booking)
        self.assertEqual(self.fast.next_available_at, MONDAY + HOUR)
        self.assertIn("1/", self.fast.current_run_summary or "")

    def test_a_booking_running_past_its_end_is_an_overrun_once_its_tester_asks_to_keep_the_machine(self):
        self.run_now(self.booking, MONDAY - 2 * HOUR, MONDAY - HOUR)
        self.assertEqual(self.state(self.fast), "available")

        self.booking._set({"overrun_state": "awaiting_review", "estimated_end": MONDAY + HOUR})

        self.assertEqual(self.state(self.fast), "overrun")
        self.assertIn(self.fast, self.env[MODEL_MACHINE].search([("availability_state", "in", ["overrun"])]))
        self.assertNotIn(self.fast, self.env[MODEL_MACHINE].search([("availability_state", "in", ["available"])]))

    def test_planned_service_repair_and_retirement_take_the_machine_out_of_use(self):
        self.slow.write(
            {
                "service_ids": [
                    Command.create(
                        {"kind": "maintenance", "downtime_start": MONDAY - HOUR, "downtime_end": MONDAY + 3 * HOUR}
                    )
                ]
            }
        )
        self.assertEqual(self.state(self.slow), "maintenance")
        self.assertEqual(self.slow.next_available_at, MONDAY + 3 * HOUR)

        self.slow.status = "under_repair"
        self.assertEqual(self.state(self.slow), "under_repair")
        self.assertFalse(self.slow.next_available_at)

    def test_a_person_outside_the_laboratory_cannot_read_the_live_status(self):
        outsider = self.create_person("Tran Van Giang", login="giang.tran")

        with self.assertRaises(AccessError):
            _state = self.fast.with_user(outsider.user_id).availability_state

    def test_a_tester_reads_the_live_status(self):
        self.assertEqual(self.fast.with_user(self.tester.user_id).availability_state, "available")

    def rows(self, person, group_field):
        return self.env[MODEL_MACHINE_BOOKING].with_user(person.user_id).get_timeline_rows(group_field)

    def test_a_tester_sees_their_own_machines_and_self_on_the_workload(self):
        self.assertEqual([row["id"] for row in self.rows(self.tester, "machine_id")], self.fast.ids)
        self.assertEqual([row["id"] for row in self.rows(self.tester, "person_id")], self.tester.ids)
        self.assertEqual(self.rows(self.tester, "department_id"), [])

    def test_the_head_of_department_sees_every_tester_and_machine_of_the_department(self):
        people = {row["id"] for row in self.rows(self.head, "person_id")}
        machines = self.rows(self.head, "machine_id")

        self.assertLessEqual({self.tester.id, self.other_tester.id}, people)
        fast = next(row for row in machines if row["id"] == self.fast.id)
        self.assertEqual((fast["state"], fast["state_label"]), ("available", "Free"))
        self.assertEqual([row["id"] for row in self.rows(self.head, "department_id")], self.department.ids)

    def test_a_person_outside_the_laboratory_has_no_workload_rows(self):
        outsider = self.create_person("Tran Van Giang", login="giang.tran")

        self.assertEqual(self.rows(outsider, "machine_id"), [])

    def preview(self, machine, person, start) -> dict:
        return self.env[MODEL_MACHINE_BOOKING_BOOK].get_preview(
            self.booking.id, machine.id, person.id, start and start.isoformat(sep=" ")
        )

    def test_the_preview_waits_for_a_tester(self):
        preview = self.preview(self.fast, self.env["medilab.person"], MONDAY)

        self.assertEqual(preview["verdict"], "incomplete")
        self.assertIn("Choose the tester", preview["message"])

    def test_the_preview_of_the_booking_own_slot_is_free(self):
        preview = self.preview(self.fast, self.tester, self.booking.starts_at)

        self.assertEqual(preview["verdict"], "free")
        self.assertEqual([lane["kind"] for lane in preview["lanes"]], ["machine", "person"])

    def test_the_preview_of_a_machine_under_repair_is_not_free(self):
        self.slow.status = "under_repair"

        preview = self.preview(self.slow, self.tester, self.booking.starts_at)

        self.assertEqual(preview["verdict"], "conflict")

    def test_the_preview_of_a_slot_after_the_due_date_is_late(self):
        self.test.due_date = self.booking.starts_at

        preview = self.preview(self.fast, self.tester, self.booking.starts_at)

        self.assertEqual(preview["verdict"], "late")
