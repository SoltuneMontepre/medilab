from freezegun import freeze_time

from odoo.tests import tagged

from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_AUTHORIZATION, MODEL_SAMPLE_TEST


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestTesterQueueSlot(ScheduleInvariantsCase):
    """A lead test waits in the department's queue; the tester may test lead, the other tester may not."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.env[MODEL_PARAMETER_AUTHORIZATION].search(
            [("parameter_id", "=", cls.parameter.id), ("person_id", "=", cls.other_tester.id)]
        ).unlink()

    def setUp(self):
        super().setUp()
        self.queued = self.new_test()
        self.testing_task(self.queued)

    def slot_seen_by(self, person):
        test = self.env[MODEL_SAMPLE_TEST].with_user(person.user_id).browse(self.queued.id)
        return test.read(["recommended_machine_id", "recommended_start", "recommended_end"])[0]

    def test_an_authorized_tester_sees_the_proposed_slot_of_a_queued_task(self):
        seen = self.slot_seen_by(self.tester)

        self.assertEqual(seen["recommended_start"], MONDAY)
        self.assertTrue(seen["recommended_machine_id"])

    def test_a_tester_not_authorized_sees_no_slot(self):
        seen = self.slot_seen_by(self.other_tester)

        self.assertEqual((seen["recommended_start"], seen["recommended_machine_id"]), (False, False))
