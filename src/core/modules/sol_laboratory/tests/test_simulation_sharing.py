from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY, calibrated
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE, MODEL_MACHINE_METHOD, MODEL_TEST_REQUEST

LOAD = timedelta(hours=4)


@freeze_time(MONDAY - timedelta(minutes=5))
@tagged("post_install", "-at_install")
class TestSimulationSharing(ScheduleInvariantsCase):
    """ICP-MS 1 measures lead in 4-hour loads of up to 20 samples; the AAS machines are under repair."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        (cls.fast | cls.slow).write({"status": "under_repair"})
        cls.icp_ms = cls.env[MODEL_MACHINE].create(calibrated({"code": "ICPMS-1", "name": "ICP-MS 1"}))
        cls.metals = cls.env[MODEL_MACHINE_METHOD].create(
            {"machine_id": cls.icp_ms.id, "method_id": cls.pair.method_id.id, "duration_minutes": 240, "capacity": 20}
        )

    def test_new_work_of_one_method_shares_one_load(self):
        simulated = self.env[MODEL_TEST_REQUEST]._simulate_ways([self.pair] * 5, MONDAY)

        self.assertEqual(simulated["finish"], MONDAY + LOAD)
        self.assertFalse(simulated["missing"])
