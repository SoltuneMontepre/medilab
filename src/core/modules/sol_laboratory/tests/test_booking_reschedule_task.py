from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_MACHINE_BOOKING_BOOK, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import DECIDE_MOVE_ACTION

LATER = MONDAY + timedelta(hours=2)
RESCHEDULE_TYPE = "sol_laboratory.task_type_booking_reschedule"
REASON = "Internal proficiency test that morning."


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestBookingRescheduleTask(SchedulingCase):
    """A tester asks the Lab Head, the only holder of the lab head role, to move their reserved booking; the Lab Head's
    task waits until the move is approved or refused, and is cancelled when the move is taken back or dropped."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lab_head = cls.create_person(
            "Tran Thi Lan",
            cls.department,
            "lan.tran",
            permissions=("sample_test.read.all", "machine_booking.read.all", "machine_booking.edit.all"),
        )
        cls.lab_head.tz = "UTC"
        cls.env.ref(RESCHEDULE_TYPE).role_id = cls.sole_lab_head(cls.lab_head)

    def reserved(self, test=None):
        test = test or self.test
        self.testing_task(test, self.tester)
        return test.booking_ids.filtered(lambda booking: booking.status == "scheduled")

    def ask(self, booking, start=LATER):
        dialog = (
            self.env[MODEL_MACHINE_BOOKING_BOOK]
            .with_user(self.tester.user_id)
            .with_context(default_booking_id=booking.id)
            .create({"machine_id": self.fast.id, "starts_at": start, "move_reason": REASON})
        )
        dialog.action_confirm()

    def move_tasks(self, booking):
        return self.env[MODEL_TASK].search(
            [
                ("type_id", "=", self.env.ref(RESCHEDULE_TYPE).id),
                ("document_model", "=", MODEL_MACHINE_BOOKING),
                ("document_id", "=", booking.id),
            ]
        )

    def test_asking_to_move_gives_the_lab_head_one_task_that_opens_the_booking(self):
        booking = self.reserved()

        self.ask(booking)
        self.ask(booking, LATER + timedelta(hours=1))

        task = self.move_tasks(booking)
        self.assertEqual(len(task), 1)
        self.assertEqual(
            (task.assignee_id, task.status, task.action), (self.lab_head, "assigned", DECIDE_MOVE_ACTION)
        )
        self.assertEqual(task.deadline, MONDAY + timedelta(hours=24))
        action = task.with_user(self.lab_head.user_id).action_open_document()
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_MACHINE_BOOKING, booking.id))

    def test_approving_the_move_ends_the_task(self):
        booking = self.reserved()
        self.ask(booking)

        booking.with_user(self.lab_head.user_id).action_approve_move()

        self.assertEqual(self.move_tasks(booking).status, "done")

    def test_refusing_the_move_ends_the_task(self):
        booking = self.reserved()
        self.ask(booking)

        booking.with_user(self.lab_head.user_id)._refuse_move("The calibration of AAS 1 is planned then.")

        self.assertEqual(self.move_tasks(booking).status, "done")

    def test_a_move_the_tester_takes_back_cancels_the_task(self):
        booking = self.reserved()
        self.ask(booking)

        booking.with_user(self.tester.user_id).action_take_back_move()

        self.assertEqual(self.move_tasks(booking).status, "cancelled")

    def test_a_booking_that_leaves_its_slot_or_is_cancelled_cancels_the_task(self):
        returned, cancelled = self.reserved(), self.reserved(self.new_test())
        self.ask(returned)
        self.ask(cancelled, LATER + timedelta(hours=1))

        returned.sudo()._set({"status": "proposed"})
        cancelled.with_user(self.head.user_id).action_cancel()

        self.assertFalse(returned.has_move_request or cancelled.has_move_request)
        self.assertEqual(self.move_tasks(returned).status, "cancelled")
        self.assertEqual(self.move_tasks(cancelled).status, "cancelled")

    def test_a_move_already_waiting_gets_its_task_once(self):
        booking = self.reserved()
        booking.sudo()._set({"requested_start": LATER, "requested_machine_id": self.fast.id, "move_reason": REASON})
        self.assertFalse(self.move_tasks(booking))

        self.env[MODEL_MACHINE_BOOKING]._open_missing_move_tasks()
        self.env[MODEL_MACHINE_BOOKING]._open_missing_move_tasks()

        self.assertEqual(len(self.move_tasks(booking)), 1)
