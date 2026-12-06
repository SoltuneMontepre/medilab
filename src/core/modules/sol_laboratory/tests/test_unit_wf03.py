import re
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import format_datetime

from .location_case import LocationCase
from .mobile_phones import push_token
from .plan_proposals import PlanProposesOnly
from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MAIL,
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_NOTIFICATION_PREFERENCE,
    MODEL_OVERTIME,
    MODEL_PARAMETER_METHOD,
    MODEL_PUSH_DELIVERY,
    MODEL_SAMPLE_TEST,
    MODEL_SCHEDULED_JOB,
    MODEL_TASK,
    MODEL_TASK_REASSIGN,
    MODEL_TESTING_METHOD_STEP,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    CHANNEL_EMAIL,
    CHANNEL_POPUP,
    CHANNEL_PUSH,
    EVENT_TASK_REMINDER,
    INBOX_BUS_NOTIFICATION,
    VIETNAM_ZONE,
)
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

ASSIGNED_EVENT = "sol_laboratory.event_task_assigned"
APPROVED_EVENT = "sol_laboratory.event_machine_booking_approved"
REMIND = "notifications.remind"
SLOT = timedelta(minutes=15)
RUN = 3 * SLOT
# Monday 18:00 UTC, after the testers' working hours.
EVENING = MONDAY.replace(hour=18)
TASK_FIELDS = ["status", "assignee_id", "assigned_by_id", "department_id", "reassign_reason", "write_date"]


def escaped(value):
    """The text value, escaped for a regular expression."""
    return re.escape(assert_instance(value, str))


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestUnitWf03(PlanProposesOnly, ScheduleInvariantsCase, LocationCase):
    """One AAS machine runs lead in 40 minutes after a 20-minute weighing in a bookable room. The head of department
    assigns, approves and records OverTime; the tester keeps a phone for push notifications."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slow.status = "under_repair"
        cls.department.manager_id = cls.head.employee_id
        cls.env[MODEL_TESTING_METHOD_STEP].create(
            {
                "method_id": cls.method.id,
                "sequence": 1,
                "duration_minutes": 20,
                "instruction": "Weigh",
                "location_id": cls.room.id,
            }
        )
        cls.grant(cls.head, "overtime.read.own_department", "overtime.create.own_department", "sample_test.edit.all")
        for person in cls.tester | cls.other_tester | cls.head:
            person.user_id.partner_id.email = f"{person.user_id.login}@anphu.example"
        cls.reminder_event = cls.env[MODEL_MAIL_MESSAGE_SUBTYPE].search([("code", "=", EVENT_TASK_REMINDER)], limit=1)
        cls.device = push_token(cls.env, cls.tester.user_id, "tester-phone")

    def notices(self, event, record):
        """The messages of the event about the record, and the partners they went to."""
        messages = self.env[MODEL_MAIL_MESSAGE].search(
            [("model", "=", record._name), ("res_id", "=", record.id), ("subtype_id", "=", self.env.ref(event).id)]
        )
        return messages, messages.notification_ids.res_partner_id

    def reassign(self, tasks, **vals):
        """The head's assign dialog on the tasks, filled with the values."""
        wizard = self.as_person(self.env[MODEL_TASK_REASSIGN], self.head).with_context(active_ids=tasks.ids)
        return wizard.create(vals)

    def assign_sample(self, task, assignee):
        """The head assigns the task's sample to the assignee from the queue's Assign Sample; yields the result."""
        action = task.with_user(self.head.user_id).action_assign_sample()
        wizard = Form(self.env[MODEL_TASK_REASSIGN].with_user(self.head.user_id).with_context(**action["context"]))
        wizard.assignee_id = assignee
        return wizard.save().action_confirm()

    def assignment(self, reader):
        """The tester, assigner and reason of the last move the form of the test shows the reader, read afresh as a new
        request reads them."""
        self.env.invalidate_all()
        test = self.as_person(self.test, reader)
        return test.tester_id, test.testing_assigned_by_id, test.testing_reassign_reason

    def booked(self, test=None, person=None):
        """The scheduled booking of a test of the person, the tester by default."""
        test = test or self.test
        person = person or self.tester
        self.testing_task(test, person)
        return self.schedule(test, person)

    def state(self, tests, task):
        """The scheduling state of the tests and the task's assignment, read from the database."""
        graph = self.graph(tests)
        return graph, task.read(TASK_FIELDS)

    def claim_button(self, view):
        buttons = assert_instance(
            etree.fromstring(assert_instance(self.env.ref(view).arch, str)).xpath("//button[@name='action_claim']"),
            list,
        )
        self.assertEqual(len(buttons), 1, view)
        return buttons[0]

    def assert_claimed_by_tester(self, task):
        """The task and its test are the tester's, the task left the queue for their to-do list and the plan proposes
        the test's booking for them; nobody was told the task was assigned."""
        self.assertEqual((task.status, task.assignee_id, task.assigned_by_id), ("assigned", self.tester, self.tester))
        self.assertEqual(self.test.status, "assigned")
        tasks = self.env[MODEL_TASK].with_user(self.tester.user_id)
        self.assertNotIn(task, tasks.search([("in_my_queue", "=", True)]))
        self.assertIn(task, tasks.search([("is_mine", "=", True)]))
        booking = self.test.booking_ids
        self.assertEqual(
            (booking.status, booking.person_id, booking.machine_id, booking.starts_at),
            ("proposed", self.tester, self.fast, MONDAY),
        )
        self.assertFalse(self.notices(ASSIGNED_EVENT, task)[0])

    def test_a_tester_claims_a_testing_task_from_the_awaiting_tasks_list(self):
        task = self.testing_task(self.test)
        self.assertFalse(self.claim_button("sol_laboratory.view_medilab_task_awaiting_list").get("invisible"))
        tasks = self.env[MODEL_TASK].with_user(self.tester.user_id)
        self.assertIn(task, tasks.search([("in_my_queue", "=", True)]))

        tasks.browse(task.ids).action_claim()

        self.assert_claimed_by_tester(task)

    def test_a_tester_claims_a_testing_task_from_the_sample_tests_to_claim(self):
        task = self.testing_task(self.test)
        tests = self.env[MODEL_SAMPLE_TEST].with_user(self.tester.user_id)
        self.assertIn(self.test, tests.search([("can_claim", "=", True)]))

        tests.browse(self.test.ids).action_claim_testing_task()

        self.assert_claimed_by_tester(task)
        self.assertNotIn(self.test, tests.search([("can_claim", "=", True)]))
        self.assertIn(self.test, tests.search([("is_mine", "=", True)]))

    def test_a_tester_claims_a_testing_task_from_its_form(self):
        task = self.testing_task(self.test)
        self.assertEqual(self.claim_button("sol_laboratory.view_medilab_task_form").get("invisible"), "not in_my_queue")
        form = self.as_person(task, self.tester)
        self.assertTrue(form.in_my_queue)

        form.action_claim()

        self.assert_claimed_by_tester(task)

    def test_claiming_a_cancelled_testing_task_from_its_form_is_refused(self):
        task = self.testing_task(self.test)
        self.as_person(self.test, self.head).action_cancel("Not enough sample left to test lead.")
        self.assertEqual(task.status, "cancelled")
        before = self.state(self.test, task)

        with self.assertRaisesRegex(UserError, f"^{escaped(task.name)} is already claimed.$"):
            self.as_person(task, self.tester).action_claim()

        self.assertEqual(self.state(self.test, task), before)

    def test_an_authorized_tester_of_another_department_cannot_claim_its_task(self):
        task = self.testing_task(self.test)
        self.authorize(self.microbiologist, self.parameter)
        before = self.state(self.test, task)
        self.assertNotIn(
            task, self.env[MODEL_TASK].with_user(self.microbiologist.user_id).search([("in_my_queue", "=", True)])
        )

        with self.assertRaisesRegex(UserError, f"^{escaped(task.name)} waits in a queue you do not belong to.$"):
            self.as_person(task, self.microbiologist).action_claim()

        self.assertEqual(self.state(self.test, task), before)

    def test_an_unauthorized_tester_of_another_department_is_told_the_queue_is_not_theirs(self):
        task = self.testing_task(self.test)
        self.assertFalse(
            self.env["medilab.parameter.authorization"].search(
                [("person_id", "=", self.microbiologist.id), ("parameter_id", "=", self.parameter.id)]
            )
        )
        before = self.state(self.test, task)

        with self.assertRaisesRegex(UserError, f"^{escaped(task.name)} waits in a queue you do not belong to.$"):
            self.as_person(task, self.microbiologist).action_claim()

        self.assertEqual(self.state(self.test, task), before)

    def test_assigning_a_sample_assigns_its_testing_tasks_and_tells_the_tester_who_assigned_each(self):
        copper = self.create_parameter("Copper (Cu)", self.group)
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": copper.id, "method_id": self.method.id, "department_id": self.department.id}
        )
        self.offer(copper, self.sample_type, way)
        self.authorize(self.tester, copper)
        second = self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": copper.id})
        tasks = self.testing_task(self.test) | self.testing_task(second)

        result = self.assign_sample(tasks[0], self.tester)

        self.assertEqual(result["params"]["message"], f"2 tasks go to {self.tester.name}.")
        for task in tasks:
            self.assertEqual((task.status, task.assignee_id, task.assigned_by_id), ("assigned", self.tester, self.head))
            messages, partners = self.notices(ASSIGNED_EVENT, task)
            self.assertEqual(partners, self.tester.user_id.partner_id)
            self.assertIn(f"{task.name} was assigned to you.", messages.body or "")
            self.assertEqual(messages.author_id, self.head.user_id.partner_id)

    def test_reassigning_a_booked_testing_task_keeps_the_reason_and_returns_the_booking_to_the_new_tester(self):
        task = self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        self.assertEqual(booking.status, "scheduled")

        result = self.reassign(
            task, department_id=self.department.id, assignee_id=self.other_tester.id, reason="Cuong is on leave"
        ).action_confirm()

        self.assertEqual(result["params"]["message"], f"{task.display_name} goes to {self.other_tester.name}.")
        self.assertEqual(
            (task.status, task.assignee_id, task.assigned_by_id, task.reassign_reason),
            ("assigned", self.other_tester, self.head, "Cuong is on leave"),
        )
        self.assertEqual((booking.status, booking.person_id), ("proposed", self.other_tester))
        self.assertFalse(booking.calendar_event_id | booking.room_event_ids)
        messages, partners = self.notices(ASSIGNED_EVENT, task)
        self.assertEqual(partners, self.other_tester.user_id.partner_id)
        self.assertIn(f"{task.name} was assigned to you.", messages.body or "")

    def test_the_sample_test_shows_its_new_tester_who_assigned_it_and_the_reason_for_the_move(self):
        task = self.testing_task(self.test, self.tester)
        outsider = self.create_person("Vo Thi Hoa", self.microbiology, "hoa.vo", permissions=("sample_test.read.all",))

        self.reassign(
            task, department_id=self.department.id, assignee_id=self.other_tester.id, reason="Cuong is on leave"
        ).action_confirm()

        for reader in self.head | self.tester | self.other_tester:
            self.assertEqual(self.assignment(reader), (self.other_tester, self.head, "Cuong is on leave"), reader.name)
        self.assertEqual(self.assignment(outsider), (self.other_tester, self.head, False))

    def test_an_assignment_without_a_reason_clears_the_reason_of_the_last_move(self):
        task = self.testing_task(self.test, self.tester)
        self.reassign(
            task, department_id=self.department.id, assignee_id=False, reason="Cuong is on leave"
        ).action_confirm()
        self.assertEqual(self.assignment(self.head)[2], "Cuong is on leave")

        self.reassign(task, department_id=self.department.id, assignee_id=self.other_tester.id).action_confirm()

        self.assertFalse(task.reassign_reason)
        self.assertEqual(self.assignment(self.head), (self.other_tester, self.head, False))
        self.reassign(
            task, department_id=self.department.id, assignee_id=False, reason="Dung is on leave"
        ).action_confirm()

        self.as_person(task, self.tester).action_claim()

        self.assertEqual((task.assignee_id, task.reassign_reason), (self.tester, False))

    def test_the_sample_test_log_records_the_move_of_its_testing_task(self):
        task = self.testing_task(self.test, self.tester)
        outsider = self.create_person("Vo Thi Hoa", self.microbiology, "hoa.vo", permissions=("sample_test.read.all",))

        self.reassign(
            task, department_id=self.department.id, assignee_id=self.other_tester.id, reason="Cuong is on leave"
        ).action_confirm()

        for reader in self.tester | outsider:
            moves = self.as_person(self.test, reader).log_ids.filtered(
                lambda entry: (entry.document_model, entry.document_id, entry.action) == (MODEL_TASK, task.id, "edit")
            )
            changes = moves.change_ids
            self.assertIn(
                (
                    "assignee_id",
                    f"{self.tester.name} (#{self.tester.id})",
                    f"{self.other_tester.name} (#{self.other_tester.id})",
                ),
                [(change.field_name, change.old_value, change.new_value) for change in changes],
                reader.name,
            )
            # The reason is free text; the form shows it only to the department's people and those who read the task.
            self.assertNotIn("reassign_reason", changes.mapped("field_name"), reader.name)

    def test_the_reassignment_notice_gives_the_reason(self):
        tasks = self.testing_task(self.test, self.tester)

        self.reassign(
            tasks, department_id=self.department.id, assignee_id=self.other_tester.id, reason="Cuong is on leave"
        ).action_confirm()

        messages, partners = self.notices(ASSIGNED_EVENT, tasks)
        self.assertEqual(partners, self.other_tester.user_id.partner_id)
        self.assertIn(f"{tasks.name} was assigned to you. Reason: Cuong is on leave", messages.body or "")

    def test_reassigning_a_booked_testing_task_without_a_reason_keeps_the_dialog_open_and_changes_nothing(self):
        task = self.testing_task(self.test, self.tester)
        self.schedule(self.test, self.tester)
        arch = etree.fromstring(
            assert_instance(self.env.ref("sol_laboratory.view_medilab_task_reassign_form").arch, str)
        )
        (reason,) = assert_instance(arch.xpath("//field[@name='reason']"), list)
        self.assertEqual(reason.get("required"), "reason_required")
        wizard = self.reassign(task, department_id=self.department.id, assignee_id=self.other_tester.id)
        self.assertTrue(wizard.reason_required)
        before = self.state(self.test, task)

        with self.assertRaisesRegex(
            UserError, f"^Give a reason for moving {escaped(task.name)} to another person or department.$"
        ):
            wizard.action_confirm()

        self.assertEqual(self.state(self.test, task), before)
        self.assertFalse(self.notices(ASSIGNED_EVENT, task)[0])

    def test_a_whitespace_reason_does_not_reassign_a_booked_testing_task(self):
        task = self.testing_task(self.test, self.tester)
        self.schedule(self.test, self.tester)
        before = self.state(self.test, task)

        with self.assertRaisesRegex(
            UserError, f"^Give a reason for moving {escaped(task.name)} to another person or department.$"
        ):
            self.reassign(
                task, department_id=self.department.id, assignee_id=self.other_tester.id, reason="  \n\t"
            ).action_confirm()

        self.assertEqual(self.state(self.test, task), before)
        self.assertFalse(self.notices(ASSIGNED_EVENT, task)[0])

    def test_a_booked_testing_task_stays_in_its_department_and_keeps_its_booking(self):
        task = self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester)
        events = booking.calendar_event_id | booking.room_event_ids
        self.assertTrue(events)
        before = self.state(self.test, task)

        with self.assertRaises(ValidationError) as refusal:
            self.reassign(
                task, department_id=self.microbiology.id, assignee_id=False, reason="Needs a culture first"
            ).action_confirm()

        self.assertEqual(
            refusal.exception.args[0], f"These testing tasks stay in {self.department.name}, which tests them."
        )
        self.assertEqual(self.state(self.test, task), before)
        self.assertEqual(booking.status, "scheduled")
        self.assertEqual(events.exists(), events)
        self.assertFalse(self.notices(ASSIGNED_EVENT, task)[0])

    def test_moving_a_booked_testing_task_to_another_department_without_a_reason_changes_nothing(self):
        task = self.testing_task(self.test, self.tester)
        self.schedule(self.test, self.tester)
        wizard = self.reassign(task, department_id=self.microbiology.id, assignee_id=False)
        self.assertTrue(wizard.reason_required)
        before = self.state(self.test, task)

        with self.assertRaises(UserError):
            wizard.action_confirm()

        self.assertEqual(self.state(self.test, task), before)
        self.assertFalse(self.notices(ASSIGNED_EVENT, task)[0])

    def test_confirming_the_same_tester_without_a_reason_changes_nothing_and_tells_nobody(self):
        task = self.testing_task(self.test)
        self.assign_sample(task, self.tester)
        self.schedule(self.test, self.tester)
        told = self.notices(ASSIGNED_EVENT, task)[0].notification_ids
        before = self.state(self.test, task)
        wizard = self.reassign(task, department_id=self.department.id, assignee_id=self.tester.id)
        self.assertFalse(wizard.reason_required)

        wizard.action_confirm()

        self.assertEqual(self.state(self.test, task), before)
        self.assertEqual(self.notices(ASSIGNED_EVENT, task)[0].notification_ids, told)

    def test_a_finished_task_cannot_be_assigned_again(self):
        cancelled = self.testing_task(self.test, self.tester)
        self.as_person(self.test, self.head).action_cancel("Not enough sample left to test lead.")
        done = self.env[MODEL_TASK].create(
            {
                "type_id": self.env.ref("sol_laboratory.task_type_general").id,
                "name": "Clean fume hood 1",
                "assignee_id": self.tester.id,
                "department_id": self.department.id,
                "deadline": MONDAY + timedelta(days=1),
            }
        )
        self.as_person(done, self.tester).action_start()
        self.as_person(done, self.tester).action_done()
        for task, status in ((cancelled, "cancelled"), (done, "done")):
            with self.subTest(status=status):
                self.assertEqual(task.status, status)
                before = self.state(self.test, task)

                with self.assertRaisesRegex(
                    UserError, f"^{escaped(task.name)} is finished and cannot be assigned again.$"
                ):
                    self.reassign(
                        task, department_id=self.department.id, assignee_id=self.other_tester.id, reason="Back"
                    ).action_confirm()

                self.assertEqual(self.state(self.test, task), before)
                self.assertFalse(self.notices(ASSIGNED_EVENT, task)[0])

    def test_approving_from_the_sample_test_after_its_room_was_taken_proposes_the_recalculated_slot_first(self):
        self.testing_task(self.test, self.tester)
        self.assertEqual(self.test.booking_ids.starts_at, MONDAY)
        self.book(self.room, MONDAY, hours=0.25)

        warning = self.test.with_user(self.head.user_id).action_approve_booking()

        start = MONDAY + SLOT
        self.assertEqual(warning["params"]["type"], "warning")
        proposal = self.test.booking_ids.filtered(lambda booking: booking.status != "cancelled")
        self.assertEqual((proposal.status, proposal.starts_at), ("proposed", start))

        self.test.with_user(self.head.user_id).action_approve_booking()

        booking = self.test.booking_ids.filtered(lambda booking: booking.status == "scheduled")
        self.assertEqual(
            (booking.machine_id, booking.person_id, booking.starts_at, booking.ends_at),
            (self.fast, self.tester, start, start + RUN),
        )
        event = booking.calendar_event_id
        self.assertEqual((event.user_id, event.start, event.stop), (self.tester.user_id, start, start + RUN))
        self.assertEqual([(room.location_id, room.start) for room in booking.room_event_ids], [(self.room, start)])
        self.assertEqual((booking.task_id.planned_start, booking.task_id.planned_end), (start, start + RUN))
        messages, partners = self.notices(APPROVED_EVENT, booking)
        self.assertEqual(partners, self.tester.user_id.partner_id)
        when = notice_datetime(self.env["mail.message"]._recipient_env(self.tester.user_id.partner_id), start)
        self.assertIn(f"The booking of {booking.display_name} is approved: it starts at {when}.", messages.body or "")
        self.assert_schedule_invariants(self.test)

    def test_another_tester_of_the_department_cannot_approve_a_booking(self):
        self.testing_task(self.test, self.tester)
        booking = self.test.booking_ids
        before = self.graph(self.test)

        with self.assertRaises(AccessError):
            booking.with_user(self.other_tester.user_id).action_approve()
        with self.assertRaises(AccessError):
            self.test.with_user(self.other_tester.user_id).action_approve_booking()

        self.assertEqual(self.graph(self.test), before)
        self.assertEqual(booking.status, "proposed")
        self.assertFalse(booking.calendar_event_id | booking.room_event_ids)
        self.assertFalse(self.notices(APPROVED_EVENT, booking)[0])

    def test_a_head_approving_his_own_booking_reserves_it_without_telling_himself(self):
        task = self.testing_task(self.test, self.head)
        booking = self.test.booking_ids
        proposed = (booking.machine_id, booking.starts_at, booking.ends_at)
        self.assertEqual(proposed, (self.fast, MONDAY, MONDAY + RUN))

        booking.with_user(self.head.user_id).action_approve()

        self.assertEqual(
            (booking.status, booking.machine_id, booking.starts_at, booking.ends_at), ("scheduled", *proposed)
        )
        event = booking.calendar_event_id
        self.assertEqual((event.user_id, event.start, event.stop), (self.head.user_id, MONDAY, MONDAY + RUN))
        self.assertEqual(
            [(room.location_id, room.start, room.partner_ids) for room in booking.room_event_ids],
            [(self.room, MONDAY, self.head.user_id.partner_id)],
        )
        self.assertEqual((task.planned_start, task.planned_end), (MONDAY, MONDAY + RUN))
        self.assertFalse(self.notices(APPROVED_EVENT, booking)[0])

    def test_a_tester_cannot_move_their_booking_onto_another_booking_of_the_machine(self):
        booking = self.booked()
        other_test = self.new_test()
        other = self.booked(other_test, self.other_tester)
        self.assertEqual((other.machine_id, other.starts_at), (self.fast, MONDAY + RUN))
        tests = self.test | other_test
        before = self.graph(tests)

        with self.assertRaisesRegex(
            UserError,
            f"^{escaped(self.fast.display_name)} is not free for {escaped(booking.display_name)} at that time. The earliest free time is .+$",
        ):
            booking.with_user(self.tester.user_id).write({"starts_at": other.starts_at + SLOT})

        self.assertEqual(self.graph(tests), before)

    def test_the_head_cannot_move_a_booking_where_its_room_is_taken(self):
        booking = self.booked()
        later = MONDAY + timedelta(hours=2)
        self.book(self.room, later, hours=1)
        before = self.graph(self.test)

        with self.assertRaisesRegex(
            UserError,
            f"^{escaped(self.room.display_name)} is not free for {escaped(booking.display_name)} at that time. The earliest free time is .+$",
        ):
            booking.with_user(self.head.user_id).write({"starts_at": later})

        self.assertEqual(self.graph(self.test), before)

    def test_a_refused_move_says_so_when_its_room_is_taken_for_all_the_days_ahead(self):
        booking = self.booked()
        later = MONDAY + timedelta(hours=2)
        self.book(self.room, later, hours=15 * 24)
        before = self.graph(self.test)

        with self.assertRaisesRegex(
            UserError,
            f"^{escaped(self.room.display_name)} is not free for {escaped(booking.display_name)} at that time. No free time was found in the next 14 days.$",
        ):
            booking.with_user(self.head.user_id).write({"starts_at": later})

        self.assertEqual(self.graph(self.test), before)

    def test_a_tester_cannot_move_their_booking_outside_working_hours_without_overtime(self):
        booking = self.booked()
        before = self.graph(self.test)

        with self.assertRaisesRegex(
            UserError,
            f"^{escaped(self.tester.display_name)} is not free for {escaped(booking.display_name)} at that time. The earliest free time is .+$",
        ):
            booking.with_user(self.tester.user_id).write({"starts_at": EVENING})

        self.assertEqual(self.graph(self.test), before)

    def test_a_tester_moves_their_booking_into_recorded_overtime_with_all_its_reservations(self):
        booking = self.booked()
        overtime = self.as_person(self.env[MODEL_OVERTIME], self.head).create(
            {
                "person_id": self.tester.id,
                "starts_at": EVENING,
                "ends_at": EVENING + timedelta(hours=3),
                "reason": "Urgent lead tests would otherwise miss their due date.",
            }
        )
        recorded = overtime.read(["person_id", "starts_at", "ends_at", "reason", "write_date"])
        rooms = [(room.start - booking.starts_at, room.stop - room.start) for room in booking.room_event_ids]

        booking.with_user(self.tester.user_id).write({"starts_at": EVENING})

        self.assertEqual((booking.status, booking.starts_at, booking.ends_at), ("scheduled", EVENING, EVENING + RUN))
        event = booking.calendar_event_id
        self.assertEqual((event.start, event.stop), (EVENING, EVENING + RUN))
        self.assertEqual([(room.start - EVENING, room.stop - room.start) for room in booking.room_event_ids], rooms)
        self.assertEqual((booking.task_id.planned_start, booking.task_id.planned_end), (EVENING, EVENING + RUN))
        self.assertFalse(booking.is_pinned)
        self.assertEqual(overtime.read(["person_id", "starts_at", "ends_at", "reason", "write_date"]), recorded)
        self.assert_schedule_invariants(self.test)

    def test_the_head_cannot_clear_the_start_of_a_booking(self):
        booking = self.booked()
        before = self.graph(self.test)

        with self.assertRaisesRegex(UserError, "^Cancel the booking instead of clearing its start.$"):
            booking.with_user(self.head.user_id).write({"starts_at": False})

        self.assertEqual(self.graph(self.test), before)

    def test_another_tester_neither_sees_nor_moves_a_colleagues_booking(self):
        booking = self.booked()
        colleague = self.env[MODEL_MACHINE_BOOKING].with_user(self.other_tester.user_id)
        before = self.graph(self.test)

        self.assertNotIn(booking, colleague.search([]))
        with self.assertRaises(AccessError):
            colleague.browse(booking.id).read(["starts_at"])
        with self.assertRaises(AccessError):
            colleague.browse(booking.id).write({"starts_at": MONDAY + timedelta(hours=2)})

        self.assertEqual(self.graph(self.test), before)

    def keep_on(self, *channels):
        """The tester keeps only the channels on for task reminders."""
        preferences = self.env[MODEL_NOTIFICATION_PREFERENCE].with_user(self.tester.user_id)
        for channel in (CHANNEL_POPUP, CHANNEL_EMAIL, CHANNEL_PUSH):
            preferences.set_own(self.reminder_event, channel, channel in channels)

    def remind(self, at, runs=1):
        """Run the reminder job at the time; yields the messages sent to the inbox on the bus."""
        self.assertEqual(self.env[MODEL_SCHEDULED_JOB]._reminder_lead(), 15)
        self.tester.user_id.tz = VIETNAM_ZONE
        with freeze_time(at), patch.object(type(self.tester.user_id), "_bus_send") as sent:
            for _ in range(runs):
                self.env[MODEL_SCHEDULED_JOB]._run_key(REMIND)
        return [
            call.args[1]["message_id"] for call in sent.call_args_list if call.args[:1] == (INBOX_BUS_NOTIFICATION,)
        ]

    def reminders(self, booking):
        return self.env[MODEL_MAIL_MESSAGE].search(
            [("notification_key", "=like", f"calendar:{booking.calendar_event_id.id}:reminder:%")]
        )

    def assert_reminded(self, booking):
        """One reminder of the booking's start, titled with its task, on the task; yields it and its notification."""
        message = self.reminders(booking)
        self.assertEqual(len(message), 1)
        task = booking.task_id
        self.assertEqual((message.model, message.res_id, message.subject), (MODEL_TASK, task.id, task.name))
        start = format_datetime(self.env, booking.starts_at, tz=VIETNAM_ZONE, dt_format="short")
        self.assertEqual(message.body, f"<p>Starts at {start}.</p>")
        notification = message.notification_ids.filtered(
            lambda item: item.res_partner_id == self.tester.user_id.partner_id
        )
        self.assertEqual(len(notification), 1)
        return message, notification

    def mails(self, message):
        return self.env[MODEL_MAIL_MAIL].search(
            [("mail_message_id", "=", message.id), ("email_to", "=", self.tester.user_id.partner_id.email)]
        )

    def pushes(self, notification):
        return self.env[MODEL_PUSH_DELIVERY].search([("notification_id", "=", notification.id)])

    def test_a_booking_starting_within_the_lead_is_reminded_by_one_email(self):
        self.keep_on(CHANNEL_EMAIL)
        booking = self.booked()

        self.remind(MONDAY - timedelta(minutes=10))

        message, notification = self.assert_reminded(booking)
        mails = self.mails(message)
        self.assertEqual((len(mails), mails.state), (1, "outgoing"))
        self.assertEqual(notification.mail_mail_id, mails)

    def test_a_booking_starting_within_the_lead_is_reminded_by_one_inbox_notification(self):
        self.keep_on(CHANNEL_POPUP)
        booking = self.booked()

        inbox = self.remind(MONDAY - timedelta(minutes=10))

        message, notification = self.assert_reminded(booking)
        self.assertEqual(notification.notification_type, "inbox")
        self.assertEqual(inbox.count(message.id), 1)

    def test_a_booking_starting_within_the_lead_is_pushed_once_to_the_testers_phone(self):
        self.keep_on(CHANNEL_PUSH)
        booking = self.booked()

        self.remind(MONDAY - timedelta(minutes=10))

        _message, notification = self.assert_reminded(booking)
        pushes = self.pushes(notification)
        self.assertEqual((len(pushes), pushes.mobile_device_id), (1, self.device))

    def test_a_booking_is_reminded_exactly_at_the_lead(self):
        self.keep_on(CHANNEL_EMAIL)
        booking = self.booked()

        self.remind(MONDAY - timedelta(minutes=15))

        self.assert_reminded(booking)

    def test_a_booking_more_than_the_lead_ahead_is_not_reminded_yet(self):
        self.keep_on(CHANNEL_EMAIL)
        booking = self.booked()

        self.remind(MONDAY - timedelta(minutes=16))

        self.assertFalse(self.reminders(booking))

    def test_a_job_running_less_than_five_minutes_late_still_reminds(self):
        self.keep_on(CHANNEL_EMAIL)
        booking = self.booked()

        self.remind(MONDAY + timedelta(minutes=4))

        self.assert_reminded(booking)

    def test_a_booking_that_started_more_than_five_minutes_ago_is_not_reminded(self):
        self.keep_on(CHANNEL_EMAIL)
        booking = self.booked()

        self.remind(MONDAY + timedelta(minutes=6))

        self.assertFalse(self.reminders(booking))

    def test_running_the_job_twice_reminds_once_on_each_channel(self):
        self.keep_on(CHANNEL_EMAIL)
        booking = self.booked()

        inbox = self.remind(MONDAY - timedelta(minutes=10), runs=2)

        message, notification = self.assert_reminded(booking)
        self.assertEqual(len(self.mails(message)), 1)
        self.assertNotIn(message.id, inbox)
        self.assertFalse(self.pushes(notification))
