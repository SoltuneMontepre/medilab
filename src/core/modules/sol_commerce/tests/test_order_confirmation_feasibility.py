from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.settings import (
    CONFIRMATION_FEASIBILITY_PARAMETER,
    CONFIRMATION_REFUSE,
    CONFIRMATION_WARN,
)
from odoo.addons.sol_laboratory.constants.feasibility import (
    ANSWER_NO,
    ANSWER_UNKNOWN,
    REASON_CANNOT_PERFORM_YET,
    REASON_NOT_BEFORE_DATE,
    REASON_SUBCONTRACTOR_UNAVAILABLE,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import WAY_SETUP_ACTION
from odoo.addons.sol_laboratory.models.testing.machine_booking import _slot_length
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.scheduling_case import calibrated

MONDAY = datetime(2026, 10, 12, 8, 0)
# A run of 40 minutes, as the plan reserves it.
RUN = _slot_length(40)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOrderConfirmationFeasibility(OrderCase):
    """AAS 1 runs lead in 40 minutes for the chemist, one sample at a time. Orders of lead picked up on Monday are sent
    and paid; then tests of a request not yet confirmed take AAS 1 but for one run on their internal due date, or for
    good."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.machine = cls.env[MODEL_MACHINE].create(calibrated({"code": "AAS-1", "name": "AAS 1"}))
        cls.env[MODEL_MACHINE_METHOD].create(
            {"machine_id": cls.machine.id, "method_id": cls.method.id, "duration_minutes": 40}
        )
        cls.chemist = cls.env[MODEL_PERSON].create(
            {"name": "Nguyen Van Hoa", "login": "chemist.confirm", "department_id": cls.department.id, "tz": "UTC"}
        )
        cls.env[MODEL_PARAMETER_AUTHORIZATION].create({"person_id": cls.chemist.id, "parameter_id": cls.parameter.id})

    def setting(self, value):
        self.env["ir.config_parameter"].sudo().set_str(CONFIRMATION_FEASIBILITY_PARAMETER, value)

    def paid_order(self):
        order = self.make_quotable_order()
        order.expected_collection_date = date(2026, 10, 12)
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        return order

    def due_day(self, order):
        """The internal due date of the order's expected return date."""
        margin = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("safety_margin_days")
        return self.env[MODEL_TEST_REQUEST]._working_days_before(order.committed_date, margin)

    def leave_one_run(self, day):
        """Take AAS 1 from now on, but for one run at the start of the working day."""
        free = datetime.combine(day, time(8, 0))
        self.take_machine(MONDAY, free)
        self.take_machine(free + RUN, free + timedelta(days=30))

    def take_machine(self, start, end):
        """A test of a request not yet confirmed holds AAS 1 from the start until the end."""
        request = self.env[MODEL_TEST_REQUEST].create(
            {
                "customer_id": self.customer_record.id,
                "committed_date": date(2026, 11, 30),
                "sample_ids": [(0, 0, {"customer_sample_name": "Blocker", "sample_type_id": self.sample_type.id})],
            }
        )
        test = self.env[MODEL_SAMPLE_TEST].create(
            {"sample_id": request.sample_ids.id, "parameter_id": self.parameter.id}
        )
        blocker = self.env[MODEL_MACHINE_BOOKING].create({"machine_id": self.machine.id, "sample_test_id": test.id})
        blocker._set({"status": "scheduled", "starts_at": start, "ends_at": end})

    def confirm(self, orders):
        return orders.with_user(self.sales).action_confirm_order()

    def test_under_the_warning_setting_an_order_no_longer_in_time_is_confirmed_with_its_reason(self):
        self.setting(CONFIRMATION_WARN)
        order = self.paid_order()
        self.take_machine(MONDAY, MONDAY + timedelta(days=30))

        self.confirm(order)

        self.assertEqual(order.order_status, "confirmed")
        self.assertEqual(order.with_user(self.sales).confirmation_warning, REASON_NOT_BEFORE_DATE)

    def test_under_the_refusing_setting_an_order_no_longer_in_time_is_refused_with_its_reason(self):
        self.setting(CONFIRMATION_REFUSE)
        order = self.paid_order()
        self.take_machine(MONDAY, MONDAY + timedelta(days=30))

        with self.assertRaises(UserError) as refusal:
            self.confirm(order)

        message = str(refusal.exception)
        self.assertIn("cannot finish before the promised date", message)
        self.assertIn("Revise the quotation", message)
        self.assertNotIn(self.machine.name, message)
        self.assertNotIn(self.chemist.name, message)
        self.assertEqual(order.order_status, "claimed")

    def test_under_the_refusing_setting_an_order_without_equipment_is_refused(self):
        self.setting(CONFIRMATION_REFUSE)
        order = self.paid_order()
        self.machine.status = "under_repair"

        with self.assertRaises(UserError) as refusal:
            self.confirm(order)

        self.assertIn("No suitable equipment", str(refusal.exception))
        self.assertEqual(order.order_status, "claimed")

    def unauthorize(self):
        """Nobody may test the parameter any longer."""
        self.env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", self.parameter.id)]).unlink()

    def test_an_order_confirmed_despite_a_test_nobody_may_do_keeps_what_exactly_is_missing(self):
        self.setting(CONFIRMATION_WARN)
        order = self.paid_order()
        self.unauthorize()

        self.confirm(order)

        seen = order.with_user(self.sales)
        self.assertEqual(seen.confirmation_warning, REASON_CANNOT_PERFORM_YET)
        causes = assert_instance(seen.confirmation_warning_causes, str)
        self.assertIn("Nobody in the testing department is authorized", causes)
        self.assertNotIn(self.parameter.display_name, causes)
        self.assertTrue(seen.way_setup_needed)

    def test_a_refusal_says_what_exactly_keeps_the_laboratory_from_the_order(self):
        self.setting(CONFIRMATION_REFUSE)
        order = self.paid_order()
        self.unauthorize()

        with self.assertRaises(UserError) as refusal:
            self.confirm(order)

        message = str(refusal.exception)
        self.assertIn("Nobody in the testing department is authorized", message)
        self.assertNotIn(self.parameter.display_name, message)
        self.assertNotIn(self.chemist.name, message)

    def test_asking_the_head_gives_the_department_one_setup_task_closed_once_someone_is_authorized(self):
        self.setting(CONFIRMATION_WARN)
        order = self.paid_order()
        self.unauthorize()
        self.confirm(order)

        order.with_user(self.sales).action_ask_way_setup()
        self.assertFalse(order.way_setup_needed)
        self.assertIn(self.department.display_name, assert_instance(order.way_setup_waiting, str))
        with self.assertRaises(UserError):
            order.with_user(self.sales).action_ask_way_setup()

        tasks = self.env[MODEL_TASK].search([("action", "=", WAY_SETUP_ACTION), ("document_id", "=", self.pair.id)])
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks.department_id, self.department)
        note = assert_instance(tasks.note, str)
        self.assertIn("Nobody of", note)
        self.assertIn(order.name, note)

        self.env[MODEL_PARAMETER_AUTHORIZATION].create(
            {"person_id": self.chemist.id, "parameter_id": self.parameter.id}
        )

        self.assertEqual(tasks.status, "done")
        order.with_user(self.sales).action_check_feasibility_again()
        self.assertFalse(order.with_user(self.sales).confirmation_warning)
        self.assertFalse(order.with_user(self.sales).confirmation_warning_causes)

    def test_a_subcontractor_unavailable_after_sending_only_warns_under_the_refusing_setting(self):
        self.setting(CONFIRMATION_REFUSE)
        order = self.paid_order()
        answers = {
            "can_perform": ANSWER_NO,
            "can_perform_reason": REASON_SUBCONTRACTOR_UNAVAILABLE,
            "in_time": ANSWER_UNKNOWN,
            "in_time_reason": False,
            "earliest_date": False,
            "unmarked": 0,
        }

        with patch.object(type(order), "_feasibility_answers", return_value=answers):
            self.confirm(order)

        self.assertEqual(order.order_status, "confirmed")
        self.assertEqual(order.confirmation_warning, REASON_SUBCONTRACTOR_UNAVAILABLE)

    def test_an_order_the_laboratory_can_do_is_confirmed_under_either_setting(self):
        for value in (CONFIRMATION_WARN, CONFIRMATION_REFUSE):
            with self.subTest(setting=value):
                self.setting(value)
                order = self.paid_order()
                self.confirm(order)
                self.assertEqual((order.order_status, order.confirmation_warning), ("confirmed", False))

    def test_of_two_orders_needing_the_last_place_confirmed_together_neither_is(self):
        self.setting(CONFIRMATION_REFUSE)
        first, second = self.paid_order(), self.paid_order()
        self.leave_one_run(self.due_day(first))
        self.assertEqual(first.with_user(self.sales).in_time, "yes", "Precondition: one order takes the last run")

        with self.assertRaises(UserError) as refusal:
            self.confirm(first | second)

        self.assertIn(second.name, str(refusal.exception))
        self.assertEqual((first | second).mapped("order_status"), ["claimed", "claimed"])

    def test_of_two_orders_needing_the_last_place_only_the_first_confirmed_takes_it(self):
        self.setting(CONFIRMATION_REFUSE)
        first, second = self.paid_order(), self.paid_order()
        self.leave_one_run(self.due_day(first))
        self.assertEqual(first.with_user(self.sales).in_time, "yes", "Precondition: one order takes the last run")

        self.confirm(first)
        with self.assertRaises(UserError):
            self.confirm(second)

        self.assertEqual((first.order_status, second.order_status), ("confirmed", "claimed"))

    def test_a_paid_order_no_longer_feasible_is_revised_keeps_its_money_and_is_confirmed(self):
        self.setting(CONFIRMATION_REFUSE)
        order = self.paid_order()
        paid = order.sudo()._verified_order_amount()
        promised = order.committed_date
        self.leave_one_run(self.env[MODEL_TEST_REQUEST]._date_after_working_days(self.due_day(order), 1))
        with self.assertRaises(UserError):
            self.confirm(order)

        order.with_user(self.sales).action_revise_quotation()
        order.with_user(self.sales).action_send_quotation()

        revised = order.committed_date
        assert isinstance(revised, date) and isinstance(promised, date)
        self.assertGreater(revised, promised)
        self.assertEqual(order.sudo().payment_request_id.remaining_amount, 0)
        self.assertEqual(order.sudo()._verified_order_amount(), paid)
        order.with_user(self.sales).action_record_quotation_agreement("E-mail of the customer, 12/10/2026")
        self.confirm(order)
        self.assertEqual((order.order_status, order.confirmation_warning), ("confirmed", False))

    def test_a_confirmed_order_whose_date_changed_shows_whether_it_is_in_time(self):
        order = self.paid_order()
        self.confirm(order)
        self.assertFalse(order.with_user(self.sales).in_time, "Precondition: a confirmed order shows no answer")
        request = order.sudo().test_request_id
        committed = order.committed_date
        assert isinstance(committed, date)

        self.env["medilab.committed.date.change"].create(
            {
                "request_id": request.id,
                "new_date": committed + timedelta(days=7),
                "confirmation": "The customer agreed by phone",
            }
        )
        order.invalidate_recordset(["in_time"])
        self.assertEqual(order.with_user(self.sales).in_time, "yes")

        request.sample_ids.test_ids.write({"at_risk": True})
        order.invalidate_recordset(["in_time", "in_time_reason"])
        answers = order.with_user(self.sales).read(["in_time", "in_time_reason"])[0]
        self.assertEqual(answers["in_time"], "no")
        self.assertIn("cannot finish before the promised date", answers["in_time_reason"])

    def test_the_review_lists_what_to_settle_before_refusing(self):
        self.setting(CONFIRMATION_WARN)
        sent = self.paid_order()
        warned = self.paid_order()
        self.take_machine(MONDAY, MONDAY + timedelta(days=30))
        self.confirm(warned)
        self.env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", self.parameter.id)]).unlink()

        review = self.env["sale.order"]._feasibility_review()

        self.assertIn(f"{self.pair.display_name} [{self.department.display_name}]", review)
        self.assertIn(f"{sent.name}: can be performed no cannot_perform_yet", review)
        self.assertIn(f"{warned.name}: {REASON_NOT_BEFORE_DATE}", review)

    def test_a_draft_is_in_time_for_its_own_expected_return_date_after_a_day_off(self):
        with freeze_time("2026-10-17 08:00:00"):
            order = self.make_quotable_order()
            order.expected_collection_date = date(2026, 10, 17)
            order.requested_date = order._earliest_return_date()
            order.invalidate_recordset(["in_time"])

            self.assertEqual(order.with_user(self.sales).in_time, "yes")
