from datetime import date, datetime

from freezegun import freeze_time

from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.tests.scheduling_case import calibrated

MONDAY = datetime(2026, 10, 12, 8, 0)
PREEMPTED_FIELDS = ["preempted_test_count", "preempted_earliest_date"]


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOrderPreemption(OrderCase):
    """AAS 9 runs lead in 40 minutes for the chemist. A confirmed order of lead whose test the Lab Head preempted for
    priority work cannot finish by its expected return date."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.machine = cls.env[MODEL_MACHINE].create(calibrated({"code": "AAS-9", "name": "AAS 9"}))
        cls.env[MODEL_MACHINE_METHOD].create(
            {"machine_id": cls.machine.id, "method_id": cls.method.id, "duration_minutes": 40}
        )
        cls.chemist = cls.env[MODEL_PERSON].create(
            {"name": "Nguyen Van Hoa", "login": "chemist.preempt", "department_id": cls.department.id, "tz": "UTC"}
        )
        cls.env[MODEL_PARAMETER_AUTHORIZATION].create({"person_id": cls.chemist.id, "parameter_id": cls.parameter.id})

    def setUp(self):
        super().setUp()
        self.order = self.make_confirmed_order()
        self.test = self.order.sudo().test_request_id.sample_ids.test_ids[:1]
        # Confirming the order already told Sales of its payment; the tests look only at later notices.
        self.earlier_messages = self.order.message_ids

    def displace(self, preempted=True):
        """The test's booking was cancelled, preempted when said so, and the plan finds it no slot before its date."""
        booking = self.env[MODEL_MACHINE_BOOKING].create(
            {"machine_id": self.machine.id, "sample_test_id": self.test.id}
        )
        values = {"preempted_at": MONDAY, "preempted_reason": "Urgent recall"} if preempted else {}
        booking._set({"status": "cancelled", **values})
        self.test._flag_at_risk()

    def notices(self):
        return (self.order.message_ids - self.earlier_messages).filtered(
            lambda message: self.sales.partner_id in message.partner_ids
        )

    def test_sales_sees_the_displaced_tests_and_the_earliest_return_date_and_is_told(self):
        self.assertEqual(self.order.with_user(self.sales).read(PREEMPTED_FIELDS)[0]["preempted_test_count"], 0)

        self.displace()

        self.env.invalidate_all()
        values = self.order.with_user(self.sales).read(PREEMPTED_FIELDS)[0]
        self.assertEqual(values["preempted_test_count"], 1)
        self.assertIsInstance(values["preempted_earliest_date"], date)
        notice = str(self.notices().body)
        self.assertIn("displaced for priority work", notice)
        self.assertIn("earliest feasible return date", notice)
        # FEA-02: never a machine, a tester or a parameter.
        for name in (self.machine.name, self.chemist.name, self.parameter.name):
            self.assertNotIn(name, notice)

    def test_a_test_at_risk_for_another_reason_keeps_the_usual_notice_and_no_warning(self):
        self.displace(preempted=False)

        self.env.invalidate_all()
        self.assertEqual(self.order.with_user(self.sales).read(PREEMPTED_FIELDS)[0]["preempted_test_count"], 0)
        self.assertIn("at risk of missing the expected return date", str(self.notices().body))

    def test_the_warning_clears_once_the_test_is_back_in_time(self):
        self.displace()

        self.test.at_risk = False

        self.env.invalidate_all()
        self.assertEqual(self.order.with_user(self.sales).read(PREEMPTED_FIELDS)[0]["preempted_test_count"], 0)
