from datetime import date

from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE, MODEL_SUBCONTRACTOR, MODEL_TEST_REQUEST


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestFeasibilityReasonGroups(SchedulingCase):
    """What the order's feasibility check tells Sales names no machine, parameter, tester or time."""

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.requests = self.env[MODEL_TEST_REQUEST]

    def assert_names_nothing(self, reasons):
        text = " ".join(str(reason) for reason in reasons)
        for name in (self.parameter.name, self.pair.display_name, *self.env[MODEL_MACHINE].search([]).mapped("name")):
            self.assertNotIn(name, text)
        for person in (self.tester, self.other_tester, self.head):
            self.assertNotIn(person.name, text)

    def test_a_subcontracted_way_without_a_turnaround_gives_a_reason_group(self):
        subcontracted = self.pair.copy(
            {
                "department_id": False,
                "subcontractor_id": self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"}).id,
                "turnaround_days": 0,
            }
        )

        checked = self.requests._check_priority([self.pair, subcontracted], date(2026, 10, 13))

        self.assertTrue(checked["reasons"])
        self.assert_names_nothing(checked["reasons"])

    def test_no_free_slot_gives_a_reason_group(self):
        self.pair.turnaround_days = 1
        (self.fast | self.slow).write({"status": "under_repair"})

        checked = self.requests._check_priority([self.pair], date(2026, 10, 13))

        self.assertFalse(checked["feasible"])
        self.assertTrue(checked["reasons"])
        self.assert_names_nothing(checked["reasons"])
