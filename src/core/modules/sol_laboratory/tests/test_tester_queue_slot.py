from datetime import datetime, timedelta
from unittest.mock import patch

from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PLAN_REVISION,
    MODEL_RESOURCE_CALENDAR_LEAVES,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_PROPOSAL_MOVED
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

SLOT_FIELDS = ["recommended_machine_id", "recommended_start", "recommended_end", "recommended_run_size"]
TASK_SLOT_FIELDS = ["proposed_start", "proposed_end", "proposed_machine_id", "proposed_run_size"]
# The end of the working day after MONDAY: the internal due date of a test that cannot wait for the tester's leave.
TUESDAY_EVENING = datetime(2026, 10, 13, 17, 0)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestTesterQueueSlot(PlanProposesOnly, ScheduleInvariantsCase):
    """A lead test waits in the department's queue; the tester may test lead, the other tester may not."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.env[MODEL_PARAMETER_AUTHORIZATION].search(
            [("parameter_id", "=", cls.parameter.id), ("person_id", "=", cls.other_tester.id)]
        ).unlink()
        cls.grant(cls.tester, "task.read.own_department", "task.edit.own_department")
        cls.grant(cls.other_tester, "task.read.own_department", "task.edit.own_department")

    def setUp(self):
        super().setUp()
        self.queued = self.new_test()
        self.task = self.testing_task(self.queued)

    def slot_seen_by(self, person, test=None):
        test = self.env[MODEL_SAMPLE_TEST].with_user(person.user_id).browse((test or self.queued).ids)
        return test.read(SLOT_FIELDS)[0]

    def test_an_authorized_tester_sees_the_proposed_slot_of_a_queued_task(self):
        seen = self.slot_seen_by(self.tester)
        task = self.env[MODEL_TASK].with_user(self.tester.user_id).browse(self.task.ids)

        self.assertEqual(seen["recommended_start"], MONDAY)
        self.assertTrue(seen["recommended_machine_id"])
        self.assertEqual(seen["recommended_run_size"], 1)
        slot = task.read(TASK_SLOT_FIELDS)[0]
        self.assertEqual(
            (slot["proposed_start"], slot["proposed_end"], slot["proposed_machine_id"], slot["proposed_run_size"]),
            (MONDAY, seen["recommended_end"], seen["recommended_machine_id"], 1),
        )
        self.assertGreater(slot["proposed_end"], MONDAY)

    def test_the_task_lists_and_form_show_the_whole_proposed_slot_marked_as_proposed(self):
        tasks = self.env[MODEL_TASK].with_user(self.tester.user_id)
        screens = [
            ("sol_laboratory.view_medilab_task_queue_list", "list"),
            ("sol_laboratory.view_medilab_task_awaiting_list", "list"),
            ("sol_laboratory.view_medilab_task_form", "form"),
        ]
        for xmlid, view_type in screens:
            arch = tasks.get_views([(self.env.ref(xmlid).id, view_type)])["views"][view_type]["arch"]
            fields = assert_instance(etree.fromstring(arch).xpath("//field[starts-with(@name, 'proposed_')]"), list)
            shown = {field.get("name"): field for field in fields}
            with self.subTest(view=xmlid):
                self.assertLessEqual({*TASK_SLOT_FIELDS, "proposed_previous_start"}, set(shown))
                if view_type == "list":
                    for name in TASK_SLOT_FIELDS:
                        self.assertTrue(shown[name].get("decoration-info"), name)

    def test_a_tester_not_authorized_sees_no_slot_and_cannot_claim(self):
        seen = self.slot_seen_by(self.other_tester)
        task = self.env[MODEL_TASK].with_user(self.other_tester.user_id).browse(self.task.ids)

        self.assertEqual((seen["recommended_start"], seen["recommended_machine_id"]), (False, False))
        self.assertEqual([task.read(TASK_SLOT_FIELDS)[0][name] for name in TASK_SLOT_FIELDS], [False, False, False, 0])
        with self.assertRaises((UserError, AccessError)):
            task.action_claim()

    def test_claiming_works_the_slot_out_for_the_claimer_and_tells_nobody(self):
        messages = self.env[MODEL_MAIL_MESSAGE]
        with patch.object(type(messages), "raise_event", autospec=True) as told:
            self.env[MODEL_TASK].with_user(self.tester.user_id).browse(self.task.ids).action_claim()

        seen = self.slot_seen_by(self.tester)
        booking = self.queued.booking_ids.filtered(lambda booking: booking.status == "proposed")
        self.assertEqual((booking.person_id, seen["recommended_start"]), (self.tester, MONDAY))
        self.assertFalse(booking.previous_start)
        self.assertFalse([call for call in told.call_args_list if call.args[1] == EVENT_MACHINE_BOOKING_PROPOSAL_MOVED])

    def test_the_head_assigning_the_task_shows_the_tester_a_slot_in_their_working_time(self):
        self.task.with_user(self.head.user_id).write({"assignee_id": self.tester.id, "status": "assigned"})

        seen = self.slot_seen_by(self.tester)
        self.assertEqual(seen["recommended_start"], MONDAY)
        self.assertFalse(self.slot_seen_by(self.other_tester)["recommended_start"])

    def give_leave_until_after_tuesday(self, person):
        self.env[MODEL_RESOURCE_CALENDAR_LEAVES].create(
            {
                "name": "Annual leave",
                "resource_id": person.resource_id.id,
                "date_from": MONDAY - timedelta(hours=8),
                "date_to": TUESDAY_EVENING + timedelta(hours=7),
            }
        )

    def test_claiming_without_free_time_before_the_due_date_says_the_tester_is_not_free(self):
        # The head is authorized for lead and free, so the test can still be done in time by another tester.
        test = self.new_test(due_date=TUESDAY_EVENING)
        task = self.testing_task(test)
        self.give_leave_until_after_tuesday(self.tester)

        self.env[MODEL_TASK].with_user(self.tester.user_id).browse(task.ids).action_claim()

        booking = test.booking_ids.filtered(lambda booking: booking.status == "proposed")
        self.assertEqual((booking.person_id, booking.starts_at), (self.tester, False))
        self.assertFalse(self.env[MODEL_TASK].with_user(self.tester.user_id).browse(task.ids).proposed_start)
        self.assertEqual((test.outsourcing_suggested, test.at_risk), (False, True))
        self.assertTrue(test.tester_not_free)

        self.authorize(self.other_tester, self.parameter)
        task.with_user(self.head.user_id).write(
            {"assignee_id": self.other_tester.id, "reassign_reason": "Cuong is on leave"}
        )

        self.assertTrue(self.slot_seen_by(self.other_tester, test)["recommended_start"])
        self.assertEqual((test.outsourcing_suggested, test.at_risk), (False, False))
        self.assertFalse(test.tester_not_free)

    def test_claiming_when_no_tester_can_finish_by_the_due_date_suggests_outsourcing(self):
        test = self.new_test(due_date=TUESDAY_EVENING)
        task = self.testing_task(test)
        for machine in self.fast | self.slow:
            self.occupy(machine, MONDAY, TUESDAY_EVENING + timedelta(hours=1))

        self.env[MODEL_TASK].with_user(self.tester.user_id).browse(task.ids).action_claim()

        self.assertEqual((test.outsourcing_suggested, test.at_risk), (True, True))
        self.assertFalse(test.tester_not_free)

    def test_assigning_a_test_that_awaits_no_booking_leaves_its_outsourcing_suggestion(self):
        test = self.new_test(due_date=TUESDAY_EVENING)
        task = self.testing_task(test)
        # Its measurement was made: a correction of the result needs no new booking.
        test.status = "testing"
        self.env[MODEL_MACHINE_BOOKING]._plan(self.department)
        self.give_leave_until_after_tuesday(self.tester)

        task.with_user(self.head.user_id).write({"assignee_id": self.tester.id, "status": "assigned"})

        self.assertFalse(test.booking_ids.filtered(lambda booking: booking.status not in ("cancelled", "done")))
        self.assertFalse(test.outsourcing_suggested)
        self.assertFalse(test.tester_not_free)

    def test_a_moved_proposed_slot_shows_its_previous_start_and_tells_the_tester_once(self):
        self.testing_task(self.queued, self.tester)
        booking = self.queued.booking_ids.filtered(lambda booking: booking.status == "proposed")
        self.assertEqual(booking.starts_at, MONDAY)
        # Another test takes the machines from 08:00 to 10:00, so the plan moves the tester's slot.
        self.occupy(self.fast, MONDAY, MONDAY + timedelta(hours=2))
        messages = self.env[MODEL_MAIL_MESSAGE]
        with patch.object(type(messages), "raise_event", autospec=True) as told:
            self.occupy(self.slow, MONDAY, MONDAY + timedelta(hours=2))

        moved = [call for call in told.call_args_list if call.args[1] == EVENT_MACHINE_BOOKING_PROPOSAL_MOVED]
        self.assertEqual(len(moved), 1)
        self.assertEqual(booking.previous_start, MONDAY)
        starts = booking.starts_at
        assert isinstance(starts, datetime)
        self.assertGreaterEqual(starts, MONDAY + timedelta(hours=2))
        task = self.env[MODEL_TASK].with_user(self.tester.user_id).browse(self.task.ids)
        self.assertEqual(task.proposed_previous_start, MONDAY)

        self.schedule(self.queued, self.tester)
        self.assertFalse(booking.previous_start)

    def test_a_tester_cannot_approve_a_booking_or_read_a_plan_revision(self):
        self.testing_task(self.queued, self.tester)
        booking = self.queued.booking_ids.filtered(lambda booking: booking.status == "proposed")

        with self.assertRaises(AccessError):
            booking.with_user(self.tester.user_id).action_approve()
        with self.assertRaises(AccessError):
            self.env[MODEL_PLAN_REVISION].with_user(self.tester.user_id).search_read([], ["status"])
        self.assertEqual(booking.status, "proposed")

    def test_the_slot_names_no_customer(self):
        test = self.env[MODEL_SAMPLE_TEST].with_user(self.tester.user_id).browse(self.queued.ids)

        with self.assertRaises(AccessError):
            test.sample_id.read(["customer_sample_name"])
        self.assertNotIn(
            self.customer.name,
            str(self.env[MODEL_MACHINE_BOOKING].sudo().search([("sample_test_id", "=", self.queued.id)]).display_name),
        )
