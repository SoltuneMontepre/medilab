from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_MACHINE_METHOD

# A run of AAS 1, 40 minutes as the plan reserves it.
RUN = timedelta(minutes=45)
NINE = MONDAY + timedelta(hours=1)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestJoiningRuns(PlanProposesOnly, SchedulingCase):
    """AAS 1 takes two samples of lead in one run; a run of it is scheduled at 09:00 with one sample, for the head."""

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.env[MODEL_MACHINE_METHOD].search([("machine_id", "=", self.fast.id)]).capacity = 2
        self.scheduled(self.fast, NINE, RUN, self.head)

    def scheduled(self, machine, start, length, person):
        """A lead test of another sample, scheduled on the machine from the start for the person."""
        booking = self.env[MODEL_MACHINE_BOOKING].create(
            {"machine_id": machine.id, "sample_test_id": self.new_test().id}
        )
        booking._set(
            {
                "status": "scheduled",
                "method_id": self.pair.method_id.id,
                "starts_at": start,
                "ends_at": start + length,
                "person_id": person.id,
            }
        )
        return booking

    def arrives(self, due, assignee=None, urgent=False):
        """A lead test due at the moment, whose sample the department receives."""
        test = self.new_test(due_date=due)
        test.marked_urgent = urgent
        self.testing_task(test, assignee)
        return test

    def start(self, test):
        proposal = test.booking_ids.filtered(lambda booking: booking.status == "proposed")
        return proposal.machine_id, proposal.starts_at

    def test_a_normal_test_joins_a_later_run_with_a_place_by_its_due_date(self):
        test = self.arrives(MONDAY + timedelta(days=1, hours=9))

        self.assertEqual(self.start(test), (self.fast, NINE))

    def test_an_urgent_test_keeps_the_slot_that_finishes_first(self):
        test = self.arrives(MONDAY + timedelta(days=1, hours=9), urgent=True)

        self.assertEqual(self.start(test), (self.fast, MONDAY))

    def test_a_test_that_would_leave_another_late_by_joining_keeps_the_slot_that_finishes_first(self):
        # The other tester works on AAS 2 until 09:00, so their test, due at 09:50, finishes in time only in the 09:00
        # run, which the first test would fill by joining it.
        self.scheduled(self.slow, MONDAY, timedelta(hours=1), self.other_tester)
        first = self.arrives(MONDAY + timedelta(hours=15))
        self.assertEqual(self.start(first), (self.fast, NINE), "Precondition: alone, the first test joins the run")

        second = self.arrives(MONDAY + timedelta(minutes=110), self.other_tester)

        self.assertEqual(self.start(first), (self.fast, MONDAY))
        self.assertEqual(self.start(second), (self.fast, NINE))
