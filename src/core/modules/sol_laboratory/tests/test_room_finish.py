from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .location_case import LocationCase
from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_TESTING_METHOD_STEP


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestRoomFinish(ScheduleInvariantsCase, LocationCase):
    """Lead is digested for two hours in the meeting room after it starts on the machine, which runs it in 40 minutes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.slow.status = "under_repair"
        cls.env[MODEL_TESTING_METHOD_STEP].create(
            {
                "method_id": cls.pair.method_id.id,
                "sequence": 1,
                "duration_minutes": 120,
                "instruction": "Digest",
                "location_id": cls.room.id,
            }
        )

    def test_a_test_whose_room_step_ends_after_its_due_date_is_at_risk(self):
        test = self.new_test()
        self.testing_task(test, self.tester)
        booking = self.schedule(test, self.tester)
        self.assertEqual((booking.starts_at, booking.ends_at), (MONDAY, MONDAY + timedelta(minutes=45)))
        self.assertEqual(booking.room_event_ids.stop, MONDAY + timedelta(hours=2))

        # The machine is done by 09:00, the room step only at 10:00.
        test.sudo().write({"due_date": datetime(2026, 10, 12, 9, 0), "due_date_reason": "The customer's auditor"})
        test._refresh_risk()

        self.assertTrue(test.at_risk)
