from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_MAIL_MESSAGE,
    MODEL_TASK,
)

LATER = MONDAY + timedelta(hours=2)
APPROVED_EVENT = "sol_laboratory.event_machine_booking_approved"
PROPOSED_EVENT = "sol_laboratory.event_machine_booking_proposed"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestBookingBook(SchedulingCase):
    """The head books a testing task's machine slot for a tester from the queue or the machine schedule; the task's
    tester proposes one for the head to approve."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        (cls.tester | cls.head).user_id.partner_id.email = "lab@anphu.example"

    def book(self, booking, user, **values):
        dialog = (
            self.env[MODEL_MACHINE_BOOKING_BOOK]
            .with_user(user)
            .with_context(default_booking_id=booking.id)
            .create(values)
        )
        dialog.action_confirm()

    def notices(self, event, record):
        messages = self.env[MODEL_MAIL_MESSAGE].search(
            [("model", "=", record._name), ("res_id", "=", record.id), ("subtype_id", "=", self.env.ref(event).id)]
        )
        return messages.notification_ids.res_partner_id

    def test_the_head_books_a_queued_task_for_a_tester_at_once(self):
        task = self.testing_task(self.test)
        booking = self.test.booking_ids
        head_task = task.with_user(self.head.user_id)
        self.assertEqual((head_task.can_book_machine, head_task.can_propose_booking), (True, False))

        self.book(booking, self.head.user_id, person_id=self.tester.id, machine_id=self.slow.id, starts_at=LATER)

        self.assertEqual((task.assignee_id, task.status), (self.tester, "assigned"))
        self.assertEqual(
            (booking.status, booking.person_id, booking.machine_id, booking.starts_at, booking.is_pinned),
            ("scheduled", self.tester, self.slow, LATER, False),
        )
        self.assertEqual(self.notices(APPROVED_EVENT, booking), self.tester.user_id.partner_id)
        self.assertFalse(self.notices(PROPOSED_EVENT, booking))

    def test_the_head_gives_a_reason_to_book_for_another_tester(self):
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids

        with self.assertRaisesRegex(UserError, "Give a reason"):
            self.book(
                booking, self.head.user_id, person_id=self.other_tester.id, machine_id=self.fast.id, starts_at=LATER
            )

        self.book(
            booking,
            self.head.user_id,
            person_id=self.other_tester.id,
            reason="Away this week",
            machine_id=self.fast.id,
            starts_at=LATER,
        )
        self.assertEqual((booking.status, booking.person_id), ("scheduled", self.other_tester))

    def test_the_tester_proposes_a_slot_and_the_head_is_told(self):
        task = self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids
        tester_task = task.with_user(self.tester.user_id)
        self.assertEqual((tester_task.can_book_machine, tester_task.can_propose_booking), (False, True))
        self.assertFalse(task.with_user(self.other_tester.user_id).can_propose_booking)

        self.book(booking, self.tester.user_id, machine_id=self.slow.id, starts_at=LATER)

        self.assertEqual(
            (booking.status, booking.machine_id, booking.starts_at, booking.is_pinned),
            ("proposed", self.slow, LATER, True),
        )
        self.assertEqual(self.notices(PROPOSED_EVENT, booking), self.head.user_id.partner_id)

    def test_a_proposed_slot_waits_in_the_head_queue(self):
        task = self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids
        Task = self.env[MODEL_TASK]
        to_approve = [("proposal_to_approve", "=", True)]
        self.assertFalse(Task.with_user(self.head.user_id).search(to_approve))

        self.book(booking, self.tester.user_id, machine_id=self.slow.id, starts_at=LATER)

        self.assertEqual(Task.with_user(self.head.user_id).search(to_approve), task)
        self.assertTrue(task.with_user(self.head.user_id).proposal_to_approve)
        self.assertFalse(Task.with_user(self.other_tester.user_id).search(to_approve))

        booking.with_user(self.head.user_id).action_return_to_plan()
        self.assertFalse(Task.with_user(self.head.user_id).search(to_approve))

    def test_the_tester_cannot_book_for_another_tester(self):
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids

        self.book(
            booking, self.tester.user_id, person_id=self.other_tester.id, machine_id=self.fast.id, starts_at=LATER
        )

        self.assertEqual((booking.status, booking.person_id), ("proposed", self.tester))
