from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged
from odoo.tests.form import O2MProxy

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD, MODEL_SAMPLE_TEST, MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.constants.notifications import VIETNAM_ZONE
from odoo.addons.sol_laboratory.models.sample_collection.test_request_estimate import TestRequestEstimate
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestOrderDates(OrderCase):
    """Lead and Cadmium are tested in 5 working days; Lead also by a subcontractor in 8."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parameter.method_ids.turnaround_days = 5
        cls.other.method_ids.turnaround_days = 5

    def today(self):
        """Today in the laboratory's time zone, as the order's dates count it; the test runs on UTC."""
        return self.env[MODEL_SAMPLE_TEST]._local_day(fields.Datetime.now())

    def test_the_turnaround_is_the_longest_of_the_order_s_ways(self):
        self.other.method_ids.turnaround_days = 7

        order = self.make_quotable_order([(self.lead_product, 1), (self.package_product, 1)])

        self.assertEqual(order.turnaround_days, 7)
        estimate = order._earliest_return_date()
        assert isinstance(estimate, date)
        self.assertGreater(estimate, self.today())
        self.assertEqual(order.committed_date, estimate)

    def test_a_way_without_a_turnaround_keeps_the_quotation_from_being_sent(self):
        self.parameter.method_ids.turnaround_days = 0
        order = self.make_quotable_order()

        self.assertTrue(order.turnaround_missing)
        with self.assertRaisesRegex(UserError, "Set the standard turnaround"):
            order.with_user(self.sales).action_send_quotation()

    def test_the_expected_return_date_starts_at_the_earliest_date_and_ignores_requested_date(self):
        order = self.make_quotable_order()
        earliest = order._earliest_return_date()
        requested = self.today() + timedelta(days=60)
        order.requested_date = requested

        order.with_user(self.sales).action_send_quotation()

        self.assertEqual(order.committed_date, earliest)
        self.assertNotEqual(order.committed_date, requested)

    def test_the_turnaround_counts_from_the_expected_pickup(self):
        # Received today the samples would meet the requested date; picked up ten days later they would not.
        order = self.make_quotable_order()
        requests = self.env[MODEL_TEST_REQUEST]
        order.requested_date = requests._date_after_working_days(self.today(), order.turnaround_days)
        order.expected_collection_date = order._collection_days()[7]
        # Counted from the pickup, that date is earlier than the standard return date: Sales declines priority.
        order.with_user(self.sales).action_decline_priority()

        order.with_user(self.sales).action_send_quotation()

        committed, requested = order.committed_date, order.requested_date
        assert isinstance(committed, date)
        assert isinstance(requested, date)
        self.assertGreater(committed, requested)

    def test_without_an_advance_the_turnaround_counts_from_the_pickup(self):
        self.allow_credit()
        order = self.make_quotable_order()
        requests = self.env[MODEL_TEST_REQUEST]
        requested = requests._date_after_working_days(order.expected_collection_date, order.turnaround_days)
        order.write({"advance_method": "none", "user_id": self.head.id, "requested_date": requested})

        order.with_user(self.head).action_send_quotation()

        committed = order.committed_date
        assert isinstance(committed, date)
        assert isinstance(requested, date)
        self.assertLessEqual(committed, requested)

    @freeze_time("2026-11-25 17:30:00")
    def test_after_midnight_in_the_laboratory_the_turnaround_counts_from_the_new_day(self):
        # 17:30 UTC on 25 November is 00:30 on the 26th in Vietnam.
        self.env.company.tz = VIETNAM_ZONE
        self.allow_credit()
        order = self.make_quotable_order()
        order.write({"advance_method": "none", "user_id": self.head.id})

        order.with_user(self.head).action_send_quotation()

        from_the_new_day = self.env[MODEL_TEST_REQUEST]._date_after_working_days(date(2026, 11, 26), 5)
        self.assertEqual(order.committed_date, from_the_new_day)

    def test_a_committed_date_earlier_than_the_turnaround_allows_is_refused(self):
        order = self.make_quotable_order()
        order.committed_date = self.today()

        with self.assertRaisesRegex(UserError, "earlier than the laboratory can return results"):
            order.with_user(self.sales).action_send_quotation()

    def test_a_priority_request_must_be_decided_before_sending(self):
        order = self.make_quotable_order()
        order._set_portal_dates(order._min_requested_date().isoformat())
        self.assertEqual(order.priority_request, "requested")

        with self.assertRaisesRegex(UserError, "Accept or decline"):
            order.with_user(self.sales).action_send_quotation()

        order.with_user(self.sales).action_decline_priority()
        order.with_user(self.sales).action_send_quotation()
        self.assertFalse(order.priority)

    def test_an_infeasible_priority_request_is_refused_with_the_earliest_date(self):
        order = self.make_quotable_order()
        requested = self.today() + timedelta(days=1)
        order.write({"requested_date": requested, "priority_request": "requested"})
        earliest = self.today() + timedelta(days=9)

        with (
            patch.object(
                TestRequestEstimate,
                "_check_priority",
                return_value={"date": earliest, "feasible": False, "reasons": []},
            ),
            self.assertRaisesRegex(UserError, "earliest feasible date is"),
        ):
            order.with_user(self.sales).action_accept_priority()
        self.assertEqual(order.priority_request, "requested")

    def pick_up_later(self, order):
        """Pick the samples up 3 working days from now, so the standard return date is 8 working days away."""
        order.expected_collection_date = self.env[MODEL_TEST_REQUEST]._date_after_working_days(self.today(), 3)

    def accept_priority(self, order, requested):
        self.pick_up_later(order)
        order.write({"requested_date": requested})
        self.assertEqual(order.priority_request, "requested")
        with patch.object(
            TestRequestEstimate,
            "_check_priority",
            return_value={"date": requested, "feasible": True, "reasons": []},
        ):
            order.with_user(self.sales).action_accept_priority()

    def test_an_accepted_priority_commits_the_requested_date_and_makes_the_tests_urgent(self):
        order = self.make_quotable_order()
        # The turnaround starts tomorrow at the latest, so the advance can still be paid in time.
        requested = self.env[MODEL_TEST_REQUEST]._date_after_working_days(self.today(), 6)
        self.accept_priority(order, requested)
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        order.with_user(self.sales).action_confirm_order()

        request = order.sudo().test_request_id
        self.assertTrue(order.priority)
        self.assertEqual(order.committed_date, requested)
        self.assertTrue(request.priority)
        self.assertEqual(request.committed_date, requested)
        self.assertEqual(set(request.sample_ids.test_ids.mapped("priority")), {"urgent"})

    def test_the_advance_of_a_priority_order_is_due_before_its_turnaround_starts(self):
        order = self.make_quotable_order()
        requested = self.env[MODEL_TEST_REQUEST]._date_after_working_days(self.today(), 6)
        self.accept_priority(order, requested)

        order.with_user(self.sales).action_send_quotation()

        deadline = order.payment_deadline
        assert isinstance(deadline, datetime)
        # Never later than the end of the day the turnaround must start; the usual deadline applies when it is sooner.
        latest = order._priority_payment_deadline()
        assert isinstance(latest, datetime)
        self.assertLessEqual(deadline, latest)
        # The turnaround starts five working days before the committed date; the advance is due by the end of that day.
        self.assertLess(deadline, datetime.combine(requested, time.min))
        self.assertGreater(deadline, fields.Datetime.now())

    def test_a_priority_order_whose_turnaround_should_have_started_is_not_sent(self):
        order = self.make_quotable_order()
        self.accept_priority(order, self.today() + timedelta(days=3))

        with self.assertRaisesRegex(UserError, "Agree a later date"):
            order.with_user(self.sales).action_send_quotation()

    def test_the_dates_stop_changing_once_the_quotation_is_sent(self):
        order = self.sent_order()

        with self.assertRaisesRegex(UserError, "Revise the quotation"):
            order.with_user(self.sales).requested_date = self.today()

    def test_the_test_request_takes_the_dates_and_turnaround(self):
        order = self.make_quotable_order()
        order.requested_date = self.today() + timedelta(days=60)
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)

        order.with_user(self.sales).action_confirm_order()

        request = order.sudo().test_request_id
        self.assertEqual(request.requested_date, order.requested_date)
        self.assertEqual(request.committed_date, order.committed_date)
        self.assertEqual(request.turnaround_days, 5)

    def test_the_priority_check_reserves_nothing_and_needs_a_subcontract_turnaround(self):
        subcontracted = (
            self.env[MODEL_PARAMETER_METHOD]
            .search([("parameter_id", "=", self.parameter.id)], limit=1)
            .copy(
                {
                    "department_id": False,
                    "subcontractor_id": self.env["medilab.subcontractor"]
                    .create({"name": "Northern Testing Laboratory"})
                    .id,
                    "turnaround_days": 0,
                }
            )
        )
        bookings = self.env["medilab.machine.booking"].search_count([])

        check = self.env[MODEL_TEST_REQUEST]._check_priority(self.pair | subcontracted, self.today())

        self.assertFalse(check["feasible"])
        self.assertTrue(any("data is incomplete" in reason for reason in check["reasons"]))
        self.assertEqual(self.env["medilab.machine.booking"].search_count([]), bookings)

    def test_the_order_shows_how_its_return_date_is_reached(self):
        order = self.make_quotable_order()
        order.write({"expected_collection_date": self.today() + timedelta(days=7), "requested_date": self.today()})

        timeline = str(order.return_timeline)

        for step in ("Sample pickup", "Standard turnaround", "Expected return", "Customer asked for"):
            with self.subTest(step=step):
                self.assertIn(step, timeline)
        self.assertIn("text-warning", timeline)

        order.with_user(self.sales).action_decline_priority()
        order.with_user(self.sales).action_send_quotation()
        order.invalidate_recordset(["return_timeline"])
        self.assertIn("Expected return", str(order.return_timeline))

    def test_unsaved_order_form_simulates_return_dates_for_packages_and_pickup_changes(self):
        # The form helper loads every one-to-many's view, support requests included, which Sales cannot read.
        with Form(self.env[MODEL_SALE_ORDER].with_context(medilab_sales_order=True)) as form:
            form.customer_id = self.customer
            form.expected_collection_date = self.today() + timedelta(days=1)
            with assert_instance(form.product_line_ids, O2MProxy).new() as line:
                line.product_template_id = self.package_product
                line.sample_type_id = self.sample_type
            first_date = form.committed_date
            self.assertTrue(first_date)
            self.assertIn("Expected return", str(form.return_timeline))

            form.expected_collection_date = self.today() + timedelta(days=5)
            later_date = form.committed_date
            assert isinstance(first_date, date)
            assert isinstance(later_date, date)
            self.assertGreater(later_date, first_date)
            self.assertIn("Expected return", str(form.return_timeline))
