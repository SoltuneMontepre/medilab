from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING

LATER = MONDAY + timedelta(hours=3)


@tagged("post_install", "-at_install")
class TestMachineRelease(SchedulingCase):
    """A measurement past its end frees its machine at the end of its slot unless its tester or head asks to keep it."""

    def setUp(self):
        super().setUp()
        with freeze_time(MONDAY):
            self.testing_task(self.test, self.tester)
            self.booking = self.test.booking_ids.filtered(lambda booking: booking.status == "scheduled")
            self.booking.sudo()._set({"status": "in_progress"})

    def free_start(self):
        return (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            ._free_slot(
                self.booking.machine_id, timedelta(minutes=40), self.other_tester, LATER + timedelta(hours=4), LATER
            )
        )

    @freeze_time(LATER)
    def test_the_machine_is_free_again_when_nobody_asked_to_keep_it(self):
        self.booking._mark_overdue()

        self.assertEqual(self.booking.overrun_state, "overdue")
        self.assertEqual(self.free_start(), LATER)
        self.assertEqual(self.booking.machine_id._live_states()[self.booking.machine_id.id]["state"], "available")

    @freeze_time(LATER)
    def test_a_reported_end_keeps_the_machine_until_then(self):
        estimate = LATER + timedelta(hours=1)
        self.booking.with_user(self.tester.user_id)._report_overrun(estimate, "Digestion is slow")

        self.assertEqual(self.free_start(), estimate)
        self.assertEqual(self.booking.machine_id._live_states()[self.booking.machine_id.id]["state"], "overrun")
