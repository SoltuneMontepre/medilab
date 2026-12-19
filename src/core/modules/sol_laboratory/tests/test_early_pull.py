from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .location_case import LocationCase
from .scheduling_case import MONDAY, SchedulingCase, calibrated
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_MAIL_MESSAGE,
    MODEL_PLANNING_BOARD,
    MODEL_TESTING_METHOD_STEP,
)

MINUTE = timedelta(minutes=1)
# A run of AAS 1, 40 minutes as the plan reserves it.
RUN = timedelta(minutes=45)
AFTERNOON = MONDAY + timedelta(hours=6)
TUESDAY = MONDAY + timedelta(days=1)
TEN = TUESDAY + timedelta(hours=2)
TWO = TUESDAY + timedelta(hours=6)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestEarlyPull(SchedulingCase, LocationCase):
    """AAS 1 takes two samples of lead in one run. Lead is weighed in a bookable room for the first half hour and digested
    there from the second hour. A measurement finished early frees the rest of its rooms, and the Lab Head pulls a
    scheduled run into the time it frees."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env[MODEL_TESTING_METHOD_STEP].create(
            [
                {
                    "method_id": cls.method.id,
                    "sequence": 1,
                    "duration_minutes": 20,
                    "instruction": "Weigh",
                    "location_id": cls.room.id,
                },
                {
                    "method_id": cls.method.id,
                    "sequence": 2,
                    "duration_minutes": 30,
                    "instruction": "Rinse",
                    "location_id": cls.sampling_point.id,
                },
                {
                    "method_id": cls.method.id,
                    "sequence": 3,
                    "duration_minutes": 45,
                    "instruction": "Digest",
                    "location_id": cls.room.id,
                },
            ]
        )
        cls.env[MODEL_MACHINE_METHOD].search([("machine_id", "=", cls.fast.id)]).capacity = 2
        cls.lab_head = cls.create_person(
            "Tran Thi Lan",
            cls.department,
            "lan.tran",
            permissions=("machine_booking.read.all", "machine_booking.edit.all"),
        )

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.bookings = self.env[MODEL_MACHINE_BOOKING].sudo()

    def run_of(self, start, *people, machine=None):
        """A run from the start with one lead test on a sample of its own for each person."""
        machine = machine or self.fast
        created = self.bookings.browse()
        for person in people:
            test = self.new_test(way=self.pair)
            booking = self.bookings.create({"machine_id": machine.id, "sample_test_id": test.id})
            booking._set(
                {
                    "status": "scheduled",
                    "department_id": self.department.id,
                    "method_id": self.method.id,
                    "starts_at": start,
                    "ends_at": start + RUN,
                    "person_id": person.id,
                }
            )
            created |= booking
        return created

    def pull(self, run, start, machine=None, person=None):
        person = person or self.lab_head
        return run.with_user(person.user_id).action_pull_run(
            (machine or self.fast).id, fields.Datetime.to_string(start)
        )

    def preview(self, run, start, machine=None):
        return run.with_user(self.lab_head.user_id).preview_pull_run(
            (machine or self.fast).id, fields.Datetime.to_string(start)
        )

    def slots(self, bookings):
        return [(booking.machine_id, booking.starts_at, booking.status, booking.is_pinned) for booking in bookings]

    def room_times(self, bookings):
        return [(event.start, event.stop) for event in bookings.room_event_ids.sorted("start")]

    def refused(self, run, start, machine=None):
        """Pulling the run to start is refused and moves nothing; the refusal."""
        before = self.slots(run)
        with self.assertRaises(UserError) as refusal:
            self.pull(run, start, machine)
        self.assertEqual(self.slots(run), before)
        return str(refusal.exception)

    def test_finishing_early_frees_the_rooms_after_the_finish(self):
        booking = self.run_of(MONDAY, self.tester)
        booking.action_start()

        with freeze_time(MONDAY + 20 * MINUTE):
            booking.action_done()

        self.assertEqual(booking.finished_at, MONDAY + 20 * MINUTE)
        # The weighing ends when the measurement finished and the digestion after it is dropped.
        self.assertEqual(self.room_times(booking), [(MONDAY, MONDAY + 20 * MINUTE)])

    def test_a_measurement_finished_before_its_slot_keeps_no_event_or_rooms(self):
        booking = self.run_of(AFTERNOON, self.tester)
        event = booking.calendar_event_id
        booking.action_start()

        with freeze_time(MONDAY + 20 * MINUTE):
            booking.action_done()

        self.assertEqual((booking.status, booking.starts_at), ("done", AFTERNOON))
        self.assertFalse(booking.calendar_event_id | booking.room_event_ids | event.exists())

    def test_a_run_keeps_its_rooms_until_its_last_measurement_finishes(self):
        start = MONDAY + 15 * MINUTE
        run = self.run_of(start, self.tester, self.other_tester)
        run.action_start()

        with freeze_time(start + 10 * MINUTE):
            run[0].action_done()
        self.assertEqual(len(run.room_event_ids), 2)
        self.assertEqual(self.room_times(run)[-1], (start + 60 * MINUTE, start + 105 * MINUTE))

        with freeze_time(start + 20 * MINUTE):
            run[1].action_done()
        self.assertEqual(self.room_times(run), [(start, start + 20 * MINUTE)])

    def test_the_lab_head_pulls_a_shared_run_into_the_time_freed_early(self):
        early = self.run_of(MONDAY, self.head)
        early.action_start()
        run = self.run_of(AFTERNOON, self.tester, self.other_tester)
        start = MONDAY + 15 * MINUTE

        with freeze_time(MONDAY + 5 * MINUTE):
            self.assertIn("AAS 1", self.refused(run, start))
        with freeze_time(MONDAY + 10 * MINUTE):
            early.action_done()
            self.assertEqual(self.preview(run, start), {"tone": "ok", "verdict": "Free"})
            self.pull(run, start)

        self.assertEqual(self.slots(run), [(self.fast, start, "scheduled", True)] * 2)
        self.assertEqual(set(run.mapped("ends_at")), {start + RUN})
        self.assertEqual(set(run.calendar_event_id.mapped("start")), {start})
        self.assertEqual(
            self.room_times(run),
            [(start, start + 30 * MINUTE), (start + 60 * MINUTE, start + 105 * MINUTE)],
        )
        for booking in run:
            notices = self.env[MODEL_MAIL_MESSAGE].search(
                [("notification_key", "=like", f"machine_booking:{booking.id}:%:moved")]
            )
            self.assertEqual(len(notices), 1, "Each tester of the run is told")

    def test_a_pulled_run_joins_a_run_with_places(self):
        joined = self.run_of(TEN, self.head)
        run = self.run_of(TWO, self.tester)

        self.assertEqual(self.preview(run, TEN)["verdict"], "Joins the run: 2 of 2 samples")
        self.pull(run, TEN)

        self.assertEqual(run._sharing(), joined)

    def test_only_the_lab_head_pulls_a_run(self):
        run = self.run_of(TWO, self.tester)

        for person in (self.head, self.tester):
            with self.assertRaises(AccessError):
                self.pull(run, TEN, person=person)
            with self.assertRaises(AccessError):
                run.with_user(person.user_id).preview_pull_run(self.fast.id, fields.Datetime.to_string(TEN))
        self.assertEqual(self.slots(run), [(self.fast, TWO, "scheduled", False)])

    def test_the_board_lets_only_the_lab_head_drag_scheduled_runs(self):
        self.department.manager_id = self.head.employee_id
        booking = self.run_of(TWO, self.tester)
        board = self.env[MODEL_PLANNING_BOARD]

        data = board.with_user(self.lab_head.user_id).get_planning_data(
            department_id=self.department.id, start=fields.Date.to_string(TUESDAY)
        )
        head_data = board.with_user(self.head.user_id).get_planning_data(start=fields.Date.to_string(TUESDAY))

        self.assertTrue(data["is_lab_head"])
        self.assertFalse(head_data["is_lab_head"])
        row = next(row for row in data["bookings"] if row["id"] == booking.id)
        self.assertEqual(row["minutes_by_machine"], {str(self.fast.id): 40, str(self.slow.id): 70})

    def test_a_pull_is_refused_where_a_resource_is_not_free(self):
        run = self.run_of(TWO, self.tester, self.other_tester)
        unlinked = self.env[MODEL_MACHINE].create(calibrated({"code": "AAS-3", "name": "AAS 3"}))

        self.assertIn("not linked", self.refused(run, TEN, unlinked))
        self.slow.status = "under_repair"
        self.assertIn("not in use", self.refused(run, TEN, self.slow))
        # Before the tester's working day.
        self.assertIn(self.tester.name, self.refused(run, TUESDAY - timedelta(hours=1)))
        self.assertIn("earlier", self.refused(run, TWO + timedelta(hours=1)))
        self.assertEqual(self.preview(run, TEN, unlinked)["tone"], "bad")

    def test_a_pull_is_refused_when_the_run_has_no_place_or_a_tester_or_room_is_taken(self):
        run = self.run_of(TWO, self.tester, self.other_tester)
        self.run_of(TEN, self.head)
        self.assertIn("full", self.refused(run, TEN))

        self.run_of(TUESDAY, self.tester, machine=self.slow)
        self.assertIn(self.tester.name, self.refused(run, TUESDAY))

        self.book(self.room, TUESDAY + timedelta(hours=5), hours=0.5)
        self.assertIn(self.room.name, self.refused(run, TUESDAY + timedelta(hours=5)))

    def test_a_run_that_started_does_not_move(self):
        run = self.run_of(TWO, self.tester)
        run._set({"status": "in_progress"})

        self.assertIn("has started", self.refused(run, TEN))

    def test_joining_a_run_still_warns_of_a_slot_ending_after_the_due_date(self):
        self.run_of(TEN, self.head)
        run = self.run_of(TWO, self.tester)
        run.sample_test_id.sudo().due_date = TEN + timedelta(minutes=10)

        preview = self.preview(run, TEN)

        self.assertEqual(preview["tone"], "warn")
        self.assertIn("Joins the run: 2 of 2 samples", preview["verdict"])
        self.assertIn("Ends after its due date", preview["verdict"])
