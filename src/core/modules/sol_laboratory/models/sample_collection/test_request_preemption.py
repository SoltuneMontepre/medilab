from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import HORIZON_DAYS
from odoo.addons.sol_laboratory.models.testing.machine_booking import OPEN_STATUSES as OPEN_BOOKING_STATUSES
from odoo.addons.sol_laboratory.models.testing.sample_test import OPEN_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestPreemptionBase
else:
    TestRequestPreemptionBase = object


# Yêu Cầu Thử Nghiệm: the tests the Lab Head's preemption of their bookings left unable to finish by their internal due
# date, as Sales may see them: how many, and the earliest return date the laboratory can give, never a machine, tester,
# parameter or time of day.
class TestRequestPreemption(models.Model, TestRequestPreemptionBase):
    _inherit = MODEL_TEST_REQUEST

    if not TYPE_CHECKING:
        # How many open tests of the request lost their booking to higher-priority work and cannot finish by their
        # internal due date; 0 once a later expected return date or more capacity brings them back in time.
        preempted_test_count = fields.Integer(compute="_compute_preempted")
        # The earliest return date the laboratory can give for those tests; empty when it finds none within the
        # planning horizon.
        preempted_earliest_date = fields.Date(compute="_compute_preempted")

    def _compute_preempted(self):
        tests = self._preempted_tests()
        for request in self:
            own = tests.filtered(lambda test, request=request: test.sample_id.request_id == request)
            request.preempted_test_count = len(own)
            request.preempted_earliest_date = request._earliest_return_of(own) if own else False

    def _preempted_tests(self):
        """The open tests of the requests whose booking the Lab Head preempted and that are at risk of missing their
        internal due date."""
        return (
            self.env[MODEL_SAMPLE_TEST]
            .sudo()
            .search(
                [
                    ("sample_id.request_id", "in", self.ids),
                    ("status", "in", OPEN_STATUSES),
                    ("at_risk", "=", True),
                    ("booking_ids.preempted_at", "!=", False),
                ]
            )
        )

    def _earliest_return_of(self, tests):
        """The earliest return date by which every test can finish: the day the last finishes, where its open booking
        has a slot, or else in the earliest free slot for its tester, plus the safety margin in working days; False when
        one cannot finish within the planning horizon. Nothing scheduled moves for it, so the priority work keeps the
        slot it took."""
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        horizon = fields.Datetime.now() + timedelta(days=HORIZON_DAYS)
        finishes = []
        for test in tests:
            booking = test.booking_ids.filtered(
                lambda item: item.status in OPEN_BOOKING_STATUSES and bool(item.starts_at)
            )[:1]
            if booking:
                finish = booking._planned_finish()
            else:
                found = bookings._recommend(
                    test, test._testing_task().assignee_id, test._testing_department(), due_date=horizon
                )
                finish = found and bookings._slot_finish(found)
            if not finish:
                return False
            finishes.append(finish)
        margin = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("safety_margin_days")
        return self._return_date_after(tests._local_day(max(finishes)), margin)
