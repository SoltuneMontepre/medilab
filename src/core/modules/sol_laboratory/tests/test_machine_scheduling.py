from datetime import timedelta

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from .plan_proposals import PlanProposesOnly
from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_METHOD,
    MODEL_SUBCONTRACTOR,
    MODEL_TASK,
)

SLOT = timedelta(minutes=15)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestMachineScheduling(PlanProposesOnly, SchedulingCase):
    def propose(self, test, person):
        """The booking the department's plan proposes for the test once it is assigned to the person."""
        self.testing_task(test, person)
        return test.booking_ids

    def test_a_forty_minute_run_takes_three_slots(self):
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        self.assertEqual(booking.machine_id, self.fast)
        self.assertEqual(booking.status, "scheduled")
        self.assertEqual((booking.starts_at, booking.ends_at), (MONDAY, MONDAY + 3 * SLOT))
        self.assertEqual(self.test.parameter_method_id, self.pair)

    def test_the_recommendation_finishes_soonest_within_the_due_date(self):
        self.testing_task(self.test, self.tester)
        self.assertEqual(self.test.recommended_machine_id, self.fast)
        self.assertEqual(self.test.recommended_method_id, self.pair)
        self.assertEqual((self.test.recommended_start, self.test.recommended_end), (MONDAY, MONDAY + 3 * SLOT))

    def test_a_test_due_soon_gets_the_next_free_slot_before_one_that_arrived_earlier(self):
        self.slow.status = "under_repair"
        earlier = self.propose(self.new_test(), self.tester)
        due_soon = self.propose(self.new_test(MONDAY + timedelta(hours=8)), self.other_tester)
        self.assertEqual(due_soon.starts_at, MONDAY)
        self.assertEqual(earlier.starts_at, MONDAY + 3 * SLOT)

    def test_bookings_of_one_machine_never_overlap(self):
        self.slow.status = "under_repair"
        second_test = self.new_test()
        self.testing_task(self.test, self.tester)
        self.testing_task(second_test, self.other_tester)
        first = self.schedule(self.test, self.tester)
        second = self.schedule(second_test, self.other_tester)
        self.assertEqual(second.starts_at, first.ends_at)
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), self.env.cr.savepoint():
            second._set({"starts_at": first.starts_at + SLOT, "ends_at": first.ends_at + SLOT})
            self.env.flush_all()

    def test_moving_a_booking_names_the_machine_that_blocks_it(self):
        self.slow.status = "under_repair"
        second_test = self.new_test()
        self.testing_task(self.test, self.tester)
        self.testing_task(second_test, self.other_tester)
        first = self.schedule(self.test, self.tester)
        second = self.schedule(second_test, self.other_tester)

        self.assertEqual((first.machine_id, second.machine_id), (self.fast, self.fast))
        with self.assertRaisesRegex(UserError, f"{self.fast.display_name} is not free for"):
            second.with_user(self.head.user_id).write({"starts_at": first.starts_at})

    def test_moving_a_booking_names_the_tester_that_blocks_it(self):
        self.testing_task(self.test, self.tester)
        second_test = self.new_test()
        self.testing_task(second_test, self.other_tester)
        first = self.schedule(self.test, self.tester)
        second = self.schedule(second_test, self.other_tester)

        self.assertNotEqual(first.machine_id, second.machine_id)
        second.with_user(self.head.user_id).write({"starts_at": first.ends_at})
        second._set({"person_id": self.tester.id})

        with self.assertRaisesRegex(UserError, f"{self.tester.display_name} is not free for"):
            second.with_user(self.head.user_id).write({"starts_at": first.starts_at})

    def test_booking_form_updates_the_end_when_its_start_changes(self):
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        later = MONDAY + timedelta(hours=2)
        form = Form(booking)

        form.starts_at = later

        self.assertEqual(fields.Datetime.to_datetime(form.ends_at), later + 3 * SLOT)

    def test_a_machine_under_repair_gets_no_bookings_and_its_bookings_move_to_another(self):
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        self.fast.status = "under_repair"
        self.assertEqual(booking.machine_id, self.slow)
        self.assertEqual(booking.status, "proposed")
        self.assertEqual((booking.starts_at, booking.ends_at), (MONDAY, MONDAY + 5 * SLOT))
        other = self.new_test()
        self.testing_task(other, self.other_tester)
        self.assertEqual(other.recommended_machine_id, self.slow)

    def test_failed_machine_without_replacement_leaves_proposal_unassigned(self):
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        self.slow.status = "under_repair"

        self.fast.status = "under_repair"

        self.assertEqual(booking.status, "proposed")
        self.assertFalse(booking.machine_id)
        self.assertFalse(booking.starts_at)
        self.assertTrue(self.test.outsourcing_suggested)

    def test_a_machine_overdue_for_calibration_gets_no_bookings(self):
        self.fast.service_ids = [
            Command.create({"kind": "calibration", "service_date": "2025-10-01", "next_due_date": "2026-10-01"})
        ]
        self.testing_task(self.test, self.tester)
        self.assertEqual(self.test.recommended_machine_id, self.slow)

    def test_a_test_no_machine_can_finish_in_time_is_suggested_for_outsourcing(self):
        subcontractor_id, _name = self.env[MODEL_SUBCONTRACTOR].name_create("Northern Testing")
        outside = self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": self.parameter.id,
                "method_id": self.method.id,
                "subcontractor_id": subcontractor_id,
            }
        )
        self.offer(self.parameter, self.sample_type, outside)
        test = self.new_test(MONDAY + timedelta(minutes=30))
        self.testing_task(test, self.tester)
        self.assertTrue(test.outsourcing_suggested)
        self.assertFalse(test.recommended_machine_id)
        self.assertEqual(test.subcontracted_method_ids, outside)
        with self.assertRaises(UserError):
            self.schedule(test, self.tester)

    def test_a_scheduled_booking_shows_on_the_personal_schedule_the_machine_schedule_and_the_todo_list(self):
        task = self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        event = booking.calendar_event_id
        self.assertEqual(event.partner_ids, self.tester.user_id.partner_id)
        self.assertEqual((event.start, event.stop), (booking.starts_at, booking.ends_at))
        self.assertIn(booking, self.fast.booking_ids)
        todo = self.env[MODEL_TASK].with_user(self.tester.user_id).search([("is_mine", "=", True)])
        self.assertIn(task, todo)
        self.assertEqual((task.planned_start, task.planned_end), (booking.starts_at, booking.ends_at))
        self.assertFalse(self.env["calendar.event"].search([("medilab_task_id", "=", task.id)]))

    def test_cancelling_a_booking_gives_its_slot_to_the_plan_and_returns_its_test_to_it(self):
        self.slow.status = "under_repair"
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        waiting = self.propose(self.new_test(MONDAY + timedelta(minutes=50)), self.other_tester)
        self.assertEqual((waiting.status, waiting.starts_at), ("proposed", False))
        self.assertTrue(waiting.sample_test_id.outsourcing_suggested)
        booking.with_user(self.tester.user_id).action_cancel()
        self.assertFalse(booking.calendar_event_id)
        self.assertEqual((waiting.status, waiting.starts_at), ("proposed", MONDAY))
        self.assertFalse(waiting.sample_test_id.outsourcing_suggested)
        returned = self.test.booking_ids - booking
        self.assertEqual((returned.status, returned.starts_at), ("proposed", MONDAY + 3 * SLOT))

    def test_moving_the_calendar_event_moves_the_booking_only_to_a_free_slot(self):
        self.slow.status = "under_repair"
        second_test = self.new_test()
        self.testing_task(self.test, self.tester)
        self.testing_task(second_test, self.other_tester)
        booking = self.schedule(self.test, self.tester)
        self.schedule(second_test, self.other_tester)
        event = booking.calendar_event_id.with_user(self.head.user_id)
        with self.assertRaises(UserError):
            event.write({"start": MONDAY + SLOT, "stop": MONDAY + 4 * SLOT})
        later = MONDAY + timedelta(hours=2)
        event.write({"start": later, "stop": later + timedelta(hours=1)})
        self.assertEqual((booking.starts_at, booking.ends_at), (later, later + 3 * SLOT))
        self.assertEqual(event.stop, later + 3 * SLOT)

    def test_the_head_moves_a_booking_from_its_form_and_the_calendar(self):
        self.slow.status = "under_repair"
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        waiting = self.propose(self.new_test(MONDAY + timedelta(minutes=50)), self.other_tester)
        own, head = booking.with_user(self.tester.user_id), booking.with_user(self.head.user_id)
        for view_type in ("form", "calendar"):
            self.assertNotIn('edit="False"', head.get_view(view_type=view_type)["arch"])

        later = MONDAY + timedelta(hours=2)
        head.write({"starts_at": later, "ends_at": later + SLOT})

        self.assertEqual((booking.starts_at, booking.ends_at), (later, later + 3 * SLOT))
        self.assertEqual((waiting.status, waiting.starts_at), ("proposed", MONDAY))
        with self.assertRaisesRegex(UserError, "The scheduler sets"):
            own.write({"person_id": self.other_tester.id})
        own.action_start()
        with self.assertRaisesRegex(UserError, "Only a scheduled booking can be moved"):
            head.write({"starts_at": MONDAY + timedelta(hours=4)})

    def test_a_tester_is_never_booked_twice_at_the_same_time(self):
        second_test = self.new_test()
        self.testing_task(self.test, self.tester)
        self.testing_task(second_test, self.tester)
        first = self.schedule(self.test, self.tester)
        second = self.schedule(second_test, self.tester)
        self.assertGreaterEqual(second.starts_at, first.ends_at)

        with self.assertRaisesRegex(UserError, "is not free"):
            second.with_user(self.head.user_id).write({"starts_at": first.starts_at})

    def test_moving_a_booking_respects_and_releases_the_edit_lock(self):
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        own = booking.with_user(self.tester.user_id)
        head = booking.with_user(self.head.user_id)

        self.assertEqual(own.lock_take(), {"taken": True})
        with self.assertRaisesRegex(UserError, "is editing"):
            head.write({"starts_at": MONDAY + timedelta(hours=1)})
        own.lock_release("left")

        self.assertEqual(head.lock_take(), {"taken": True})
        head.write({"starts_at": MONDAY + timedelta(hours=1)})
        self.assertEqual(own.lock_take(), {"taken": True})

    def test_only_the_person_running_a_test_and_their_head_adjust_its_booking(self):
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        with self.assertRaises(AccessError):
            booking.with_user(self.other_tester.user_id).action_cancel()
        booking.with_user(self.head.user_id).write({"starts_at": MONDAY + timedelta(hours=1)})
        self.assertEqual(booking.starts_at, MONDAY + timedelta(hours=1))
        booking.with_user(self.head.user_id).action_cancel()
        self.assertEqual(booking.status, "cancelled")

    def test_an_earlier_calibration_date_sends_the_bookings_after_it_to_another_machine(self):
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        self.fast.service_ids = [
            Command.create({"kind": "calibration", "service_date": "2025-10-10", "next_due_date": "2026-10-10"})
        ]
        self.assertEqual((booking.machine_id, booking.status), (self.slow, "proposed"))
