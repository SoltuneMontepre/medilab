from unittest.mock import patch

from odoo.tests import TransactionCase

from odoo.addons.sol_laboratory.models.testing.machine_booking_plan import MachineBookingPlan


def _reserve_nothing(self, bookings):
    return self.browse()


class PlanProposesOnly(TransactionCase):
    """The plan proposes the slots it finds and reserves none, so the head's approval of each proposal is tested."""

    @classmethod
    def setUpClass(cls):
        # Before the fixtures, which plan their tests too.
        cls.startClassPatcher(patch.object(MachineBookingPlan, "_reserve_planned", _reserve_nothing))
        super().setUpClass()
