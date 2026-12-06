from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .location_case import LocationCase
from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_MACHINE_BOOKING_MOVE_REFUSE,
    MODEL_MAIL_MESSAGE,
    MODEL_PLANNING_BOARD,
    MODEL_TASK,
    MODEL_TESTING_METHOD_STEP,
)

LATER = MONDAY + timedelta(hours=2)
WEIGHING = timedelta(minutes=30)
PROPOSED_EVENT = "sol_laboratory.event_machine_booking_proposed"
DECIDED_EVENT = "sol_laboratory.event_machine_booking_move_decided"
REASON = "Internal proficiency test that morning."
REFUSAL = "The calibration of AAS 1 is planned then."


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestBookingMoveRequests(SchedulingCase, LocationCase):
    """A tester asks the Lab Head to move their reserved booking with a reason and keeps its slot, calendar event and
    room until the Lab Head approves or refuses the move; heads of department and testers decide no move."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.lab_head = cls.create_person(
            "Tran Thi Lan",
            cls.department,
            "lan.tran",
            permissions=("sample_test.read.all", "machine_booking.read.all", "machine_booking.edit.all"),
        )
        cls.lab_head.tz = "UTC"
        (cls.tester | cls.head | cls.lab_head).user_id.notification_type = "inbox"
        # The method weighs in a bookable room for the first half hour.
        cls.env[MODEL_TESTING_METHOD_STEP].create(
            {
                "method_id": cls.method.id,
                "sequence": 1,
                "duration_minutes": 30,
                "instruction": "Weigh",
                "location_id": cls.room.id,
            }
        )

    def reserved(self, test=None, person=None):
        test = test or self.test
        self.testing_task(test, person or self.tester)
        return test.booking_ids.filtered(lambda booking: booking.status == "scheduled")

    def book(self, booking, person, **values):
        dialog = (
            self.env[MODEL_MACHINE_BOOKING_BOOK]
            .with_user(person.user_id)
            .with_context(default_booking_id=booking.id)
            .create({"machine_id": self.fast.id, "starts_at": LATER, **values})
        )
        dialog.action_confirm()

    def ask(self, booking, **values):
        self.book(booking, self.tester, move_reason=REASON, **values)

    def slot(self, booking):
        """Where the booking is reserved: its start and machine, its calendar event and its room."""
        rooms = [(event.start, event.stop) for event in booking.room_event_ids]
        return booking.starts_at, booking.machine_id, booking.calendar_event_id.start, rooms

    def notices(self, event, booking):
        return self.env[MODEL_MAIL_MESSAGE].search(
            [("model", "=", booking._name), ("res_id", "=", booking.id), ("subtype_id", "=", self.env.ref(event).id)]
        )

    def refuse(self, booking, person, reason=REFUSAL):
        action = booking.with_user(person.user_id).action_refuse_move()
        dialog = (
            self.env[MODEL_MACHINE_BOOKING_MOVE_REFUSE]
            .with_user(person.user_id)
            .with_context(**action["context"])
            .create({"reason": reason})
        )
        dialog.action_refuse()

    def test_a_tester_reserves_a_free_slot_of_a_proposed_booking_at_once_and_cancels_their_booking(self):
        booking = self.reserved()
        booking.sudo()._set({"status": "proposed"})

        self.book(booking, self.tester, machine_id=self.slow.id)

        self.assertEqual(
            (booking.status, booking.machine_id, booking.starts_at, booking.booked_by_id),
            ("scheduled", self.slow, LATER, self.tester),
        )
        booking.with_user(self.tester.user_id).action_cancel()
        self.assertEqual(booking.status, "cancelled")

    def test_a_tester_cannot_move_a_reserved_booking_from_its_form_or_calendar(self):
        booking = self.reserved()
        kept = self.slot(booking)
        event = booking.calendar_event_id.with_user(self.tester.user_id)

        for name, move in {
            "form": lambda: booking.with_user(self.tester.user_id).write({"starts_at": LATER}),
            "calendar": lambda: event.write({"start": LATER, "stop": LATER + timedelta(hours=1)}),
        }.items():
            with (
                self.subTest(entry=name),
                self.assertRaisesRegex(UserError, "Ask the Lab Head"),
                self.env.cr.savepoint(),
            ):
                move()
            self.env.invalidate_all()
            self.assertEqual(self.slot(booking), kept)

    def test_book_machine_asks_the_lab_head_and_keeps_the_reserved_slot(self):
        booking = self.reserved()
        kept = self.slot(booking)
        self.assertTrue(booking.room_event_ids)
        preview = (
            self.env[MODEL_MACHINE_BOOKING_BOOK]
            .with_user(self.tester.user_id)
            .get_preview(booking.id, self.fast.id, self.tester.id, fields.Datetime.to_string(LATER))
        )
        self.assertIn("Needs the Lab Head's approval. You keep", preview["approval"])

        self.ask(booking)

        self.assertEqual((booking.status, *self.slot(booking)), ("scheduled", *kept))
        self.assertEqual(
            (booking.requested_start, booking.requested_machine_id, booking.move_reason), (LATER, self.fast, REASON)
        )
        self.assertTrue(booking.has_move_request)
        notice = self.notices(PROPOSED_EVENT, booking)
        self.assertIn(self.lab_head.user_id.partner_id, notice.notification_ids.res_partner_id)
        self.assertNotIn(self.head.user_id.partner_id, notice.notification_ids.res_partner_id)
        self.assertIn(REASON, str(notice.body))

    def test_a_move_without_a_reason_or_to_a_busy_or_unlinked_slot_is_refused(self):
        booking = self.reserved()
        other = self.reserved(self.new_test(), self.other_tester)
        other.with_user(self.head.user_id)._book(LATER, self.fast)
        unlinked = self.env[MODEL_MACHINE].create({"code": "PH-1", "name": "pH meter"})

        for name, values, refusal in (
            ("no reason", {"move_reason": False}, "reason to move"),
            ("blank reason", {"move_reason": "  "}, "reason to move"),
            ("busy machine", {}, "is not free"),
            ("unlinked machine", {"machine_id": unlinked.id}, "not linked"),
        ):
            with self.subTest(name), self.assertRaisesRegex(UserError, refusal):
                self.book(booking, self.tester, **{"move_reason": REASON, **values})
        self.assertFalse(booking.has_move_request)

    def test_only_the_lab_head_approves_or_refuses_a_move(self):
        booking = self.reserved()
        self.ask(booking)

        for person in (self.head, self.tester):
            mine = booking.with_user(person.user_id)
            with self.subTest(person=person.name):
                self.assertFalse(mine.can_decide_move)
                with self.assertRaises(AccessError):
                    mine.action_approve_move()
                with self.assertRaises(AccessError):
                    mine.action_refuse_move()
                with self.assertRaises(AccessError):
                    mine._refuse_move(REFUSAL)
        self.assertTrue(booking.with_user(self.lab_head.user_id).can_decide_move)
        self.assertTrue(booking.has_move_request)

    def test_the_lab_head_sees_the_request_on_the_planning_board_and_in_the_approvals(self):
        booking = self.reserved()
        self.ask(booking)

        def row(person):
            data = self.env[MODEL_PLANNING_BOARD].with_user(person.user_id).get_planning_data(self.department.id)
            return next(item for item in data["queue"] if item["id"] == self.test.id)

        lab_head, head = row(self.lab_head), row(self.head)
        self.assertEqual((lab_head["stage"], lab_head["can_decide_move"]), ("to_approve", True))
        self.assertEqual((lab_head["move_reason"], lab_head["move_ends_late"]), (REASON, False))
        self.assertTrue(lab_head["move_request"])
        self.assertEqual((head["stage"], head["can_decide_move"]), ("scheduled", False))
        tasks = self.env[MODEL_TASK]
        self.assertIn(booking.id, tasks.with_user(self.lab_head.user_id)._dashboard_approvals()["bookings"])
        self.assertNotIn(booking.id, tasks.with_user(self.head.user_id)._dashboard_approvals()["bookings"])

    def test_the_tester_takes_back_their_move_before_the_lab_head_decides(self):
        booking = self.reserved()
        kept = self.slot(booking)
        self.ask(booking)

        with self.assertRaises(AccessError):
            booking.with_user(self.other_tester.user_id).action_take_back_move()
        booking.with_user(self.tester.user_id).action_take_back_move()

        self.assertFalse(booking.has_move_request)
        self.assertEqual((booking.move_reason, booking.move_refusal_reason), (False, False))
        self.assertEqual(self.slot(booking), kept)
        self.assertFalse(self.notices(DECIDED_EVENT, booking))

    def test_approving_moves_and_pins_the_booking_with_its_calendar_and_room_and_tells_the_tester(self):
        booking = self.reserved()
        self.assertFalse(booking.is_pinned)
        self.ask(booking, machine_id=self.slow.id)

        booking.with_user(self.lab_head.user_id).action_approve_move()

        self.assertEqual(
            (booking.status, *self.slot(booking), booking.is_pinned),
            ("scheduled", LATER, self.slow, LATER, [(LATER, LATER + WEIGHING)], True),
        )
        self.assertEqual(booking.ends_at, LATER + timedelta(minutes=75))
        self.assertEqual(booking.booked_by_id, self.lab_head)
        self.assertFalse(booking.has_move_request)
        self.assertEqual((booking.move_reason, booking.move_refusal_reason), (False, False))
        notice = self.notices(DECIDED_EVENT, booking)
        self.assertEqual(notice.notification_ids.res_partner_id, self.tester.user_id.partner_id)
        self.assertIn("approved", str(notice.body))

    def test_the_lab_head_approves_a_move_past_the_due_date_which_puts_the_test_at_risk(self):
        booking = self.reserved()
        self.test.sudo().due_date = LATER + timedelta(minutes=30)
        self.assertFalse(self.test.at_risk)
        self.ask(booking)
        self.assertTrue(booking.move_ends_late)

        booking.with_user(self.lab_head.user_id).action_approve_move()

        self.assertEqual((booking.status, booking.starts_at, booking.is_pinned), ("scheduled", LATER, True))
        self.assertTrue(self.test.at_risk)

    def test_approving_a_slot_taken_meanwhile_says_why_and_keeps_the_booking_where_it_was(self):
        booking = self.reserved()
        kept = self.slot(booking)
        self.ask(booking)
        other = self.reserved(self.new_test(), self.other_tester)
        other.with_user(self.head.user_id)._book(LATER, self.fast)

        with self.assertRaisesRegex(UserError, "is not free"):
            booking.with_user(self.lab_head.user_id).action_approve_move()

        self.assertEqual(self.slot(booking), kept)
        self.assertTrue(booking.has_move_request)

    def test_refusing_needs_a_reason_keeps_the_slot_and_tells_the_tester_why(self):
        booking = self.reserved()
        kept = self.slot(booking)
        self.ask(booking)

        with self.assertRaisesRegex(UserError, "reason to refuse"):
            booking.with_user(self.lab_head.user_id)._refuse_move(" ")
        self.refuse(booking, self.lab_head)

        self.assertEqual(self.slot(booking), kept)
        self.assertFalse(booking.has_move_request)
        self.assertEqual((booking.requested_start, booking.requested_machine_id), (False, self.env[MODEL_MACHINE]))
        self.assertEqual((booking.move_reason, booking.move_refusal_reason), (REASON, REFUSAL))
        notice = self.notices(DECIDED_EVENT, booking)
        self.assertEqual(notice.notification_ids.res_partner_id, self.tester.user_id.partner_id)
        self.assertIn(REFUSAL, str(notice.body))

        self.ask(booking)
        self.assertFalse(booking.move_refusal_reason)

    def test_a_waiting_move_is_dropped_when_the_booking_leaves_its_slot(self):
        booking = self.reserved()
        self.ask(booking)

        booking.sudo()._set({"status": "proposed"})
        booking.sudo()._set({"status": "scheduled"})

        self.assertFalse(booking.has_move_request)
        self.assertFalse(booking.requested_start or booking.requested_machine_id or booking.move_reason)

    def test_approving_a_move_of_a_tester_no_longer_authorized_is_refused(self):
        booking = self.reserved()
        kept = self.slot(booking)
        self.ask(booking)
        self.env.cr.execute(
            "DELETE FROM medilab_parameter_authorization WHERE person_id = %s AND parameter_id = %s",
            (self.tester.id, self.parameter.id),
        )
        self.env.invalidate_all()

        with self.assertRaisesRegex(ValidationError, "not authorized"):
            booking.with_user(self.lab_head.user_id).action_approve_move()

        self.assertEqual(self.slot(booking), kept)
