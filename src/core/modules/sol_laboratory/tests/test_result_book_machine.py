from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .assertions import assert_instance
from .plan_proposals import PlanProposesOnly
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_TEST_RESULT_BOOK_MACHINE


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestResultBookMachine(PlanProposesOnly, ResultCase):
    """The tester who entered a draft result without a machine books one with Book Machine: the dialog shows the
    condition of the sample and of the chosen machine, offers the half-hour starts of the last seven days at which the
    machine is free, and books only a free start that has come."""

    def open_dialog(self, result, machine=None, **values):
        return (
            self.env[MODEL_TEST_RESULT_BOOK_MACHINE]
            .with_user(self.tester.user_id)
            .create({"result_id": result.id, "machine_id": machine.id if machine else False, **values})
        )

    def measured(self, machine, start):
        """A done measurement of another test on the machine from the start, for the 45 minutes the fast machine's 40
        take in whole slots."""
        return self.env[MODEL_MACHINE_BOOKING].create(
            {
                "machine_id": machine.id,
                "sample_test_id": self.add_test().id,
                "starts_at": start,
                "ends_at": start + timedelta(minutes=45),
                "status": "done",
            }
        )

    def test_the_sample_test_opens_its_draft_result_and_the_booking_of_its_machine(self):
        result = self.enter()
        test = self.as_person(self.test, self.tester)

        self.assertEqual((test.has_draft_result, test.result_to_send_id), (True, result))
        self.assertTrue(test.can_book_result_machine)
        self.assertEqual(test.action_enter_result()["res_id"], result.id)
        action = test.action_book_result_machine()
        self.assertEqual(
            (action["res_model"], action["target"], action["context"]),
            (MODEL_TEST_RESULT_BOOK_MACHINE, "new", {"default_result_id": result.id}),
        )
        self.assertFalse(self.as_person(self.test, self.other_tester).can_book_result_machine)

    def test_the_dialog_shows_the_condition_of_the_sample_and_of_the_chosen_machine(self):
        self.sample.write({"condition": "good", "condition_note": "Seal intact, kept at 4 °C."})
        dialog = self.open_dialog(self.enter())

        self.assertEqual(dialog.available_machine_ids, self.fast | self.slow)
        condition = str(dialog.condition_html)
        self.assertIn("Good", condition)
        self.assertIn("Seal intact, kept at 4 °C.", condition)
        self.assertNotIn("Machine status", condition)
        self.assertEqual(dialog.slot_data, {"days": []})

        dialog.machine_id = self.fast
        condition = str(dialog.condition_html)
        self.assertIn("In use", condition)
        self.assertIn("2099-12-31", condition)

    def test_the_calendar_offers_the_free_half_hours_of_the_last_seven_days_in_the_users_time_zone(self):
        self.tester.tz = "Asia/Ho_Chi_Minh"
        result = self.enter()
        # 07:00 to 07:45 in Vietnam on the Monday, which holds the machine at 07:00 and 07:30.
        self.measured(self.fast, MONDAY - timedelta(hours=8))

        days = assert_instance(self.open_dialog(result, self.fast).slot_data, dict)["days"]

        self.assertEqual([day["date"] for day in days], [f"2026-10-{day:02d}" for day in range(6, 13)])
        self.assertEqual(len(days[0]["slots"]), 22)
        today = days[-1]["slots"]
        # From 08:00 to now, 15:00 in Vietnam.
        self.assertEqual(today[0], {"start": "2026-10-12 01:00:00", "label": "08:00"})
        self.assertEqual((today[-1]["label"], len(today)), ("15:00", 15))

    def test_booking_a_free_start_takes_it_as_the_results_start(self):
        result = self.enter()
        self.measured(self.fast, MONDAY - timedelta(hours=2))
        dialog = self.open_dialog(result, self.fast, starts_at=MONDAY - timedelta(hours=2))
        self.assertFalse(dialog.slot_free)

        dialog.starts_at = MONDAY - timedelta(hours=1)
        self.assertTrue(dialog.slot_free)
        self.assertEqual(dialog.action_book(), {"type": "ir.actions.act_window_close"})

        booking = result.booking_id
        self.assertEqual(
            (booking.machine_id, booking.person_id, booking.status, booking.starts_at, booking.ends_at),
            (self.fast, self.tester, "done", MONDAY - timedelta(hours=1), MONDAY - timedelta(minutes=15)),
        )
        self.assertEqual((result.machine_id, result.started_at), (self.fast, MONDAY - timedelta(hours=1)))

    def test_a_taken_start_or_one_still_to_come_is_not_booked(self):
        result = self.enter()
        self.measured(self.fast, MONDAY - timedelta(hours=2))

        with self.assertRaisesRegex(UserError, "is not free"):
            self.open_dialog(result, self.fast, starts_at=MONDAY - timedelta(hours=2)).action_book()
        with self.assertRaisesRegex(UserError, "has not started"):
            self.open_dialog(result, self.fast, starts_at=MONDAY + timedelta(minutes=30)).action_book()
        self.assertFalse(result.booking_id)
