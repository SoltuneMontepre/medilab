from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.jobs import MACHINE_BOOKINGS_OVERRUN_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE,
    MODEL_PARAMETER_METHOD,
    MODEL_SCHEDULED_JOB,
    MODEL_TEST_REQUEST,
)

OVERRUN_EVENT = "sol_laboratory.event_machine_booking_overrun"
LATE = MONDAY + timedelta(hours=1)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestMachineBookingOverrun(PlanProposesOnly, ResultCase):
    """The tester's lead test runs on AAS 1 from Monday 08:00 and is still measuring an hour later; AAS 2 is under
    repair, so a second lead test can only wait for AAS 1."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slow.status = "under_repair"
        cls.department.manager_id = cls.head.employee_id

    def setUp(self):
        super().setUp()
        self.booking = self.schedule(self.test, self.tester)
        self.booking.with_user(self.tester.user_id).action_start()
        self.other = self.add_test()

    def run_overrun_job(self):
        self.env[MODEL_SCHEDULED_JOB]._run_key(MACHINE_BOOKINGS_OVERRUN_JOB)

    def earliest_start(self):
        found = self.env[MODEL_MACHINE_BOOKING]._recommend(self.other, self.tester, self.department)
        return found and found[2]

    def report(self, person, estimated_end=None, cannot_estimate=False):
        wizard = (
            self.env[MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE]
            .with_user(person.user_id)
            .create(
                {
                    "booking_id": self.booking.id,
                    "estimated_end": estimated_end,
                    "cannot_estimate": cannot_estimate,
                    "note": "The digest needs a second run.",
                }
            )
        )
        wizard.action_confirm()
        self.booking.invalidate_recordset()

    def held_without_estimate(self):
        ways = self.env[MODEL_PARAMETER_METHOD].search([("parameter_id", "=", self.other.parameter_id.id)])
        return self.env[MODEL_TEST_REQUEST]._held_without_estimate(list(ways))

    @freeze_time(LATE)
    def test_an_overrun_frees_the_machine_until_its_tester_reports_an_end_the_head_then_approves(self):
        self.run_overrun_job()
        self.assertEqual(self.booking.overrun_state, "overdue")
        self.assertEqual(self.earliest_start(), LATE)
        self.assertFalse(self.held_without_estimate())

        self.report(self.tester, MONDAY + timedelta(hours=3))

        self.assertEqual(
            (self.booking.overrun_state, self.booking.estimated_end), ("awaiting_review", MONDAY + timedelta(hours=3))
        )
        notified = (
            self.env["mail.message"]
            .search([("model", "=", MODEL_MACHINE_BOOKING), ("res_id", "=", self.booking.id)])
            .filtered(lambda message: message.subtype_id == self.env.ref(OVERRUN_EVENT))
            .notification_ids.res_partner_id
        )
        self.assertIn(self.head.user_id.partner_id, notified)
        self.assertEqual(self.earliest_start(), MONDAY + timedelta(hours=3))
        self.assertFalse(self.held_without_estimate())

        self.booking.with_user(self.head.user_id).action_accept_overrun_estimate()

        self.assertEqual(self.booking.overrun_state, "extended")
        self.assertEqual(self.earliest_start(), MONDAY + timedelta(hours=3))
        self.assertFalse(self.held_without_estimate())
        self.assertEqual(self.booking.status, "in_progress")

    def test_a_measurement_still_running_at_its_approved_end_is_overdue_again(self):
        with freeze_time(LATE):
            self.run_overrun_job()
            self.report(self.head, MONDAY + timedelta(hours=2))
            self.assertEqual(self.booking.overrun_state, "extended")

        with freeze_time(MONDAY + timedelta(hours=3)):
            self.run_overrun_job()
            self.booking.invalidate_recordset()

            self.assertEqual((self.booking.overrun_state, self.booking.estimated_end), ("overdue", False))
            self.assertEqual(self.earliest_start(), MONDAY + timedelta(hours=3))

    @freeze_time(LATE)
    def test_an_end_no_one_can_estimate_keeps_the_machine_held(self):
        self.report(self.tester, cannot_estimate=True)
        self.assertEqual((self.booking.overrun_state, self.booking.estimated_end), ("awaiting_review", False))
        with self.assertRaisesRegex(UserError, "Only an estimated end the tester reported"):
            self.booking.with_user(self.head.user_id).action_accept_overrun_estimate()

        self.booking.with_user(self.head.user_id).action_mark_overrun_unknown()

        self.assertEqual(self.booking.overrun_state, "unknown")
        self.assertFalse(self.earliest_start())
        self.assertTrue(self.held_without_estimate())

    @freeze_time(LATE)
    def test_an_estimate_must_be_later_than_now_and_come_from_the_tester_or_the_head(self):
        with self.assertRaisesRegex(UserError, "later than now"):
            self.report(self.tester, MONDAY)
        with self.assertRaises(AccessError):
            self.booking.with_user(self.other_tester.user_id).action_report_overrun()
        with self.assertRaises(AccessError):
            self.booking.with_user(self.tester.user_id).action_mark_overrun_unknown()
        self.assertFalse(self.booking.overrun_state)

    def test_a_measurement_within_its_time_has_no_overrun_to_estimate(self):
        with self.assertRaisesRegex(UserError, "past its end"):
            self.booking.with_user(self.tester.user_id).action_report_overrun()
