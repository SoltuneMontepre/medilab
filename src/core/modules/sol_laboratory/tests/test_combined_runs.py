from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tests import tagged
from odoo.tools import SQL

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.jobs import MACHINE_BOOKINGS_COMBINE_RUNS_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_JOB_ITEM,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_MAIL_MESSAGE,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PLAN_REVISION,
    MODEL_SCHEDULED_JOB,
)
from odoo.addons.sol_laboratory.models.testing import machine_booking_combine

# A run of AAS 1, 40 minutes as the plan reserves it.
RUN = timedelta(minutes=45)
TUESDAY = MONDAY + timedelta(days=1)
TEN = TUESDAY + timedelta(hours=2)
TWO = TUESDAY + timedelta(hours=6)
# The end of Wednesday, by which every test is due unless a test says otherwise.
DUE = MONDAY + timedelta(days=2, hours=15)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestCombinedRuns(SchedulingCase):
    """AAS 1 takes four samples of lead in one run. On Tuesday it has a run at 10:00 and one at 14:00."""

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.link = self.env[MODEL_MACHINE_METHOD].search([("machine_id", "=", self.fast.id)])
        self.link.capacity = 4
        self.bookings = self.env[MODEL_MACHINE_BOOKING].sudo()

    def run_of(self, start, *people, due=DUE, machine=None):
        """A run from the start with one lead test on a sample of its own for each person."""
        machine = machine or self.fast
        created = self.bookings.browse()
        for person in people:
            test = self.new_test(due_date=due, way=self.pair)
            booking = self.bookings.create({"machine_id": machine.id, "sample_test_id": test.id})
            booking._set(
                {
                    "status": "scheduled",
                    "department_id": self.department.id,
                    "method_id": self.pair.method_id.id,
                    "starts_at": start,
                    "ends_at": start + RUN,
                    "person_id": person.id,
                }
            )
            created |= booking
        return created

    def propose(self):
        self.bookings._propose_combined_runs(self.department)
        return self.env[MODEL_PLAN_REVISION].search(
            [("department_id", "=", self.department.id), ("kind", "=", "combine"), ("status", "=", "proposed")]
        )

    def slots(self, bookings):
        return [(booking.machine_id, booking.starts_at, booking.status) for booking in bookings]

    def test_two_sparse_runs_are_proposed_as_one_and_applying_leaves_one(self):
        early = self.run_of(TEN, self.other_tester, self.head)
        late = self.run_of(TWO, self.tester, self.tester)

        revision = self.propose()

        self.assertEqual(revision.runs_saved, 1)
        self.assertEqual(revision.move_ids.booking_id, late)
        self.assertEqual(set(revision.move_ids.mapped("starts_at")), {TEN})
        revision.action_approve()
        self.assertEqual(revision.status, "applied")
        self.assertEqual(self.slots(early | late), [(self.fast, TEN, "scheduled")] * 4)
        messages = self.env[MODEL_MAIL_MESSAGE].search([("notification_key", "like", f"plan_revision:{revision.id}:%")])
        self.assertEqual(len(messages), 1, "The tester of both moved bookings is told once")
        self.assertTrue(all(str(booking.display_name) in str(messages.body) for booking in late))

    def test_a_pinned_booking_never_moves(self):
        self.run_of(TEN, self.other_tester, self.head)
        late = self.run_of(TWO, self.tester)
        late.is_pinned = True

        revision = self.propose()

        self.assertNotIn(late, revision.move_ids.booking_id)
        self.assertEqual(self.slots(late), [(self.fast, TWO, "scheduled")])

    def test_a_run_without_places_for_every_sample_is_no_destination(self):
        self.run_of(TEN, self.other_tester, self.head, self.head)
        self.run_of(TWO, self.tester, self.tester)

        self.assertFalse(self.propose())

    def test_a_move_past_the_internal_due_date_is_not_proposed(self):
        # The early run's tester is busy at 14:00 and its test is due at noon, so neither run can move.
        self.run_of(TEN, self.other_tester, due=TUESDAY + timedelta(hours=4))
        self.run_of(TEN, self.tester, machine=self.slow).is_pinned = True
        self.run_of(TWO, self.tester)

        self.assertFalse(self.propose())

    def test_approving_after_a_run_moved_works_the_revision_out_again(self):
        self.run_of(TEN, self.other_tester)
        late = self.run_of(TWO, self.tester)
        revision = self.propose()
        late._set({"starts_at": TWO + timedelta(hours=1), "ends_at": TWO + timedelta(hours=1) + RUN})

        result = revision.action_approve()

        assert isinstance(result, dict)
        self.assertEqual(result["tag"], "display_notification")
        self.assertEqual(revision.status, "cancelled")
        renewed = self.propose()
        self.assertEqual(renewed.move_ids.previous_starts_at, TWO + timedelta(hours=1))

    def test_a_tester_no_longer_authorized_refuses_the_whole_revision(self):
        self.run_of(TEN, self.other_tester)
        late = self.run_of(TWO, self.tester)
        revision = self.propose()
        self.env.cr.execute(SQL("DELETE FROM medilab_parameter_authorization WHERE person_id = %s", self.tester.id))
        self.env[MODEL_PARAMETER_AUTHORIZATION].invalidate_model()

        with self.assertRaises(UserError):
            revision.action_approve()

        self.assertEqual(self.slots(late), [(self.fast, TWO, "scheduled")])

    def test_a_capacity_lowered_before_approval_moves_nothing(self):
        early = self.run_of(TEN, self.other_tester)
        late = self.run_of(TWO, self.tester)
        revision = self.propose()
        self.link.capacity = 1

        revision.action_approve()

        self.assertEqual(revision.status, "cancelled")
        self.assertFalse(self.propose())
        self.assertEqual(self.slots(early | late), [(self.fast, TEN, "scheduled"), (self.fast, TWO, "scheduled")])

    def test_after_a_combination_is_applied_nothing_more_is_proposed(self):
        self.run_of(TEN, self.other_tester)
        self.run_of(TWO, self.tester)
        self.propose().action_approve()

        self.assertFalse(self.propose())
        self.assertEqual(self.bookings._combined_runs(self.department)[0], [])

    def test_the_same_state_queues_one_calculation(self):
        self.run_of(TEN, self.other_tester)
        items = self.env[MODEL_JOB_ITEM].sudo()
        job_items = Domain("job_id.key", "=", MACHINE_BOOKINGS_COMBINE_RUNS_JOB) & Domain(
            "item_key", "like", f"combine:{self.department.id}:%"
        )

        before = items.search_count(job_items)

        self.bookings._queue_combining(self.department)
        self.bookings._queue_combining(self.department)
        once = items.search_count(job_items)
        self.run_of(TWO, self.tester)
        self.bookings._queue_combining(self.department)

        self.assertEqual(once - before, 1)
        self.assertEqual(items.search_count(job_items) - before, 2)

    def test_a_combination_stopped_at_its_limit_goes_on_once_applied(self):
        self.run_of(TEN, self.other_tester)
        self.run_of(TWO, self.tester)
        self.run_of(TWO + timedelta(hours=1), self.head)

        with patch.object(machine_booking_combine, "COMBINE_MOVE_LIMIT", 1):
            first = self.propose()
            self.assertTrue(first.continues)
            self.assertEqual(len(first.move_ids), 1)
            first.action_approve()
            second = self.propose()
            self.assertEqual(len(second.move_ids), 1)
            second.action_approve()
            self.assertFalse(self.propose())

        scheduled = self.bookings.search([("status", "=", "scheduled"), ("department_id", "=", self.department.id)])
        self.assertEqual(set(scheduled.mapped("starts_at")), {TEN})

    def test_rejected_runs_are_not_proposed_again_and_urgent_work_replaces_a_combination(self):
        self.run_of(TEN, self.other_tester)
        self.run_of(TWO, self.tester)
        rejected = self.propose()
        rejected.action_reject()

        self.assertFalse(self.propose())

        self.run_of(TEN + timedelta(hours=1), self.head)
        self.run_of(TWO + timedelta(hours=1), self.other_tester)
        combination = self.propose()
        self.assertEqual(combination.move_ids.previous_starts_at, TWO + timedelta(hours=1))
        self.env[MODEL_PLAN_REVISION]._renew(
            self.department,
            [(combination.move_ids.booking_id[:1], (self.pair, self.slow, TEN, RUN), "proposed")],
            "Makes room for urgent work",
        )
        self.assertEqual(combination.status, "cancelled")
        self.assertFalse(self.propose(), "No combination while urgent work has a revision")

    def test_the_same_state_gives_the_same_combination(self):
        self.run_of(TEN, self.other_tester)
        self.run_of(TWO, self.tester)
        self.run_of(TWO + timedelta(hours=1), self.head)

        self.assertEqual(self.bookings._combined_runs(self.department), self.bookings._combined_runs(self.department))

    def test_the_job_combines_the_runs_of_the_state_it_was_queued_for_only(self):
        self.run_of(TEN, self.other_tester)
        self.run_of(TWO, self.tester)
        jobs = self.env[MODEL_SCHEDULED_JOB].sudo()

        def latest_item():
            self.bookings._queue_combining(self.department)
            return (
                self.env[MODEL_JOB_ITEM]
                .sudo()
                .search([("item_key", "like", f"combine:{self.department.id}:%")], order="id desc", limit=1)
            )

        stale = latest_item()
        self.run_of(TWO + timedelta(hours=1), self.head)
        jobs._handle_machine_bookings_combine_runs(stale)
        self.assertFalse(self.env[MODEL_PLAN_REVISION].search([("department_id", "=", self.department.id)]))

        jobs._handle_machine_bookings_combine_runs(latest_item())
        self.assertEqual(
            self.env[MODEL_PLAN_REVISION].search([("department_id", "=", self.department.id)]).kind, "combine"
        )
