from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .schedule_race_case import ScheduleRaceCase
from odoo.addons.sol_laboratory.constants.feasibility import ANSWER_YES
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import _slot_length


def at_the_lock(_requests, _args):
    return True


@tagged("post_install", "-at_install")
class TestLastPlaceRaces(ScheduleRaceCase):
    """The fixture's machine has one free run left before the date the orders answer for; two orders are checked and
    confirmed at once, each as confirming an order does: it locks the departments that test it, checks its answers and
    holds its tests in a confirmed request whose sample is still expected."""

    def setUp(self):
        super().setUp()
        self.committed(self.leave_one_run)
        self.addCleanup(self.committed, self.forget_orders)

    def leave_one_run(self, env):
        """Take the machine with the fixture's two tests from now until the first free run and from its end on."""
        bookings = env[MODEL_MACHINE_BOOKING].sudo()
        first, second = (bookings.search([("sample_test_id", "=", test_id)]) for test_id in self.test_ids)
        way = env[MODEL_TEST_REQUEST]._held_way(env[MODEL_SAMPLE_TEST].browse(self.test_ids[0]))
        length = _slot_length(40)
        now = fields.Datetime.now()
        start = bookings._free_slot(
            env[MODEL_MACHINE].browse(self.machine_id),
            length,
            env[MODEL_PERSON].browse(self.person_ids[0]),
            now + timedelta(days=30),
            rooms=bookings._room_steps(way),
            way=way,
        )
        assert isinstance(start, datetime), "Precondition: the machine has a free run"
        first._set({"status": "scheduled", "starts_at": now - timedelta(minutes=1), "ends_at": start})
        second._set({"status": "scheduled", "starts_at": start + length, "ends_at": start + timedelta(days=30)})
        self.answer_date = env[MODEL_SAMPLE_TEST]._local_day(start) + timedelta(days=14)

    def order(self, number, urgent=False):
        """The action of confirming an order of one test of the fixture's parameter, for the answer date."""

        def action(env):
            requests = env[MODEL_TEST_REQUEST].sudo()
            test = env[MODEL_SAMPLE_TEST].browse(self.test_ids[0])
            way = requests._held_way(test)
            requests._lock_departments(env[MODEL_DEPARTMENT].browse(self.department_id))
            answers = requests._feasibility(
                [(number, way, test.sample_id.sample_type_id)],
                fields.Datetime.now(),
                self.answer_date,
                urgent=urgent,
                order_date=self.answer_date,
            )
            if answers["in_time"] != ANSWER_YES:
                raise UserError(f"Order {number} is not in time")
            request = requests.create(
                {
                    "customer_id": test.sample_id.request_id.customer_id.id,
                    "committed_date": self.answer_date,
                    "priority": urgent,
                    "sample_ids": [
                        Command.create(
                            {
                                "customer_sample_name": f"Last place {number} {self.token}",
                                "sample_type_id": test.sample_id.sample_type_id.id,
                                "physical_state": "liquid",
                                "test_ids": [Command.create({"parameter_id": test.parameter_id.id})],
                            }
                        )
                    ],
                }
            )
            request.status = "confirmed"
            return request.id

        return action

    def forget_orders(self, env):
        requests = env[MODEL_TEST_REQUEST].search(
            [("sample_ids.customer_sample_name", "like", f"Last place % {self.token}")]
        )
        self.owned.setdefault(MODEL_SAMPLE_TEST, []).extend(requests.sample_ids.test_ids.ids)
        self.owned.setdefault(MODEL_SAMPLE, []).extend(requests.sample_ids.ids)
        self.owned.setdefault(MODEL_TEST_REQUEST, []).extend(requests.ids)

    def test_one_order_alone_takes_the_last_run(self):
        self.assertEqual(self.request(self.order(1))[0], "committed")
        self.assertEqual(self.request(self.order(2))[0], "refused")

    def test_two_orders_checked_at_once_cannot_both_take_the_last_run(self):
        outcomes = self.race(self.order(1), self.order(2), MODEL_TEST_REQUEST, "_lock_departments", at_the_lock)

        states = sorted(state for state, _result in outcomes.values())
        self.assertEqual(states, ["committed", "refused"], self.race_evidence)
        self.assertTrue(any(self.race_evidence["conflicts"].values()), self.race_evidence)

    def test_an_urgent_order_confirmed_first_leaves_no_last_run_to_an_order_checked_at_once(self):
        outcomes = self.race(
            self.order(1, urgent=True),
            self.order(2),
            MODEL_TEST_REQUEST,
            "_lock_departments",
            at_the_lock,
            commits_first="first",
        )

        self.assertEqual((outcomes["first"][0], outcomes["second"][0]), ("committed", "refused"), self.race_evidence)
        self.assertTrue(self.race_evidence["conflicts"]["second"], self.race_evidence)
