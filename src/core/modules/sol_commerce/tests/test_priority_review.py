from datetime import date, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_PRIORITY_REVIEW, MODEL_PRIORITY_REVIEW_MOVE
from odoo.addons.sol_commerce.constants.settings import PRIORITY_SURCHARGE_PARAMETER
from odoo.addons.sol_commerce.models.orders.sale_order_priority_review import SaleOrderPriorityReview
from odoo.addons.sol_laboratory.constants.feasibility import IMPACT_INFEASIBLE, IMPACT_NONE, IMPACT_RISK, IMPACT_SAFE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

REVIEW_PERMISSIONS = ("priority.review.read.all", "priority.review.edit.all", "priority.review.move.read.all")


@tagged("post_install", "-at_install")
class TestPriorityReview(OrderCase):
    """A priority request that fits the schedule is decided by Sales alone; one that moves other work waits for the
    Head of Laboratory, whose review Sales cannot read."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parameter.method_ids.turnaround_days = 5
        cls.other.method_ids.turnaround_days = 5
        cls.lab_head_person = cls.env[MODEL_PERSON].create({"name": "Pham Minh Chau", "login": "lab.head.review"})
        cls.lab_head_person.permission_ids = cls.env[MODEL_PERMISSION].search([("code", "in", REVIEW_PERMISSIONS)])
        cls.lab_head = cls.lab_head_person.user_id

    def setUp(self):
        super().setUp()
        self.env["ir.config_parameter"].sudo().set_str(PRIORITY_SURCHARGE_PARAMETER, "20")

    def priority_order(self):
        order = self.make_quotable_order()
        requests = self.env[MODEL_TEST_REQUEST]
        today = self.env[MODEL_SAMPLE_TEST]._local_day(fields.Datetime.now())
        pickup = requests._date_after_working_days(today, 3)
        order.write(
            {"expected_collection_date": pickup, "requested_date": requests._date_after_working_days(pickup, 3)}
        )
        self.assertEqual(order.priority_request, "requested")
        return order

    def outcome(self, order, impact, rows=None, day=None):
        return patch.object(
            SaleOrderPriorityReview,
            "_priority_assessment",
            return_value={"impact": impact, "date": day or order.requested_date, "reason": False, "rows": rows or []},
        )

    def check(self, order, impact, day=None):
        with self.outcome(order, impact, day=day):
            order.with_user(self.sales).action_check_priority()

    def ask(self, order, impact, day=None):
        self.check(order, impact, day)
        with self.outcome(order, impact, day=day):
            order.with_user(self.sales).action_request_priority_review()
        return self.env[MODEL_PRIORITY_REVIEW].search([("order_id", "=", order.id)], limit=1)

    def approve(self, review, impact, day=None):
        with self.outcome(review.order_id, impact, day=day):
            review.with_user(self.lab_head).action_approve()

    def later(self, order, days=2):
        return self.env[MODEL_TEST_REQUEST]._date_after_working_days(order.requested_date, days)

    def approved_infeasible(self):
        order = self.priority_order()
        later = self.later(order)
        review = self.ask(order, IMPACT_INFEASIBLE, later)
        self.approve(review, IMPACT_INFEASIBLE, later)
        return order, review, later

    def test_a_request_that_fits_is_accepted_directly(self):
        order = self.priority_order()

        self.check(order, IMPACT_NONE)
        self.assertEqual((order.priority_impact, order.priority_next), (IMPACT_NONE, "accept"))
        with self.outcome(order, IMPACT_NONE):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual((order.priority_request, order.priority_approval_path), ("accepted", "direct"))
        self.assertEqual(order.committed_date, order.requested_date)
        self.assertFalse(self.env[MODEL_PRIORITY_REVIEW].search([("order_id", "=", order.id)]))

    def test_a_request_that_moves_other_work_waits_for_the_head_of_laboratory(self):
        order = self.priority_order()
        self.check(order, IMPACT_SAFE)
        self.assertEqual(order.priority_next, "review")

        with self.outcome(order, IMPACT_SAFE):
            order.with_user(self.sales).action_accept_priority()
        self.assertEqual(order.priority_request, "requested")

        review = self.ask(order, IMPACT_SAFE)
        self.assertEqual(
            (review.status, order.priority_review_status, order.priority_next), ("pending", "pending", "wait")
        )
        task = self.env[MODEL_TASK].search([("document_model", "=", review._name), ("document_id", "=", review.id)])
        self.assertEqual(task.status, "assigned")

        self.approve(review, IMPACT_SAFE)
        self.assertEqual((review.status, order.priority_next), ("approved", "accept"))
        self.assertEqual(task.status, "done")
        with self.outcome(order, IMPACT_SAFE):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual((order.priority_request, order.priority_approval_path), ("accepted", "lab_head_review"))
        self.assertEqual(order.priority_approved_by_id, self.lab_head)

    def test_a_pending_review_tells_sales_that_the_quotation_waits_for_the_decision(self):
        order = self.priority_order()
        self.ask(order, IMPACT_SAFE)

        self.assertEqual(order.priority_next, "wait")
        self.assertIn(
            "the quotation can be sent once you accept or decline the request",
            assert_instance(order.priority_outcome, str),
        )

    def test_a_risk_to_other_customers_needs_the_head_of_laboratory(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_RISK)

        self.assertEqual(review.impact, IMPACT_RISK)
        with self.outcome(order, IMPACT_RISK):
            order.with_user(self.sales).action_accept_priority()
        self.assertEqual(order.priority_request, "requested")

    def test_an_infeasible_request_can_still_be_asked_of_the_head_of_laboratory(self):
        order = self.priority_order()
        self.check(order, IMPACT_INFEASIBLE)
        self.assertEqual(order.priority_next, "offer")

        review = self.ask(order, IMPACT_INFEASIBLE)
        review.decision_note = "The GC runs are full this week."
        review.with_user(self.lab_head).action_refuse()

        self.assertEqual((order.priority_review_status, order.priority_outcome_tone), ("refused", "danger"))
        self.assertEqual(order.priority_review_note, "The GC runs are full this week.")

    def test_an_approved_request_that_cannot_be_met_is_accepted_for_the_approved_date(self):
        order, review, later = self.approved_infeasible()
        requested = order.requested_date
        self.assertEqual((review.status, review.earliest_date, order.priority_next), ("approved", later, "accept"))
        self.assertIn("instead of", assert_instance(order.priority_outcome, str))

        with self.outcome(order, IMPACT_INFEASIBLE, day=later):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual((order.priority_request, order.priority_approval_path), ("accepted", "lab_head_review"))
        self.assertEqual((order.committed_date, order.requested_date), (later, requested))
        self.assertEqual(order._answer_date(), later)

    def test_an_approved_request_that_cannot_be_met_is_refused_when_its_date_slips(self):
        order, _review, _later = self.approved_infeasible()

        with self.outcome(order, IMPACT_INFEASIBLE, day=self.later(order, 3)):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual(order.priority_request, "requested")
        self.assertEqual((order.priority_review_status, order.priority_earliest_date), (False, self.later(order, 3)))

    def test_an_approved_request_that_cannot_be_met_keeps_the_approved_date_when_the_check_improves(self):
        order, _review, later = self.approved_infeasible()

        with self.outcome(order, IMPACT_INFEASIBLE, day=self.later(order, 1)):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual((order.priority_request, order.committed_date), ("accepted", later))

    def test_an_approved_request_that_cannot_be_met_is_checked_again_when_the_requested_date_moves_work(self):
        order, _review, _later = self.approved_infeasible()

        with self.outcome(order, IMPACT_RISK):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual(order.priority_request, "requested")
        self.assertEqual(
            (order.priority_impact, order.priority_review_status, order.priority_next), (IMPACT_RISK, False, "review")
        )

    def test_an_approved_request_that_cannot_be_met_is_accepted_for_the_requested_date_when_it_fits(self):
        order, _review, _later = self.approved_infeasible()

        with self.outcome(order, IMPACT_NONE):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual((order.priority_request, order.committed_date), ("accepted", order.requested_date))

    def test_an_approved_request_that_cannot_be_met_is_refused_without_a_date(self):
        order, _review, _later = self.approved_infeasible()

        with patch.object(
            SaleOrderPriorityReview,
            "_priority_assessment",
            return_value={"impact": IMPACT_INFEASIBLE, "date": False, "reason": "lab_data_incomplete", "rows": []},
        ):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual((order.priority_request, order.priority_earliest_date), ("requested", False))

    def test_the_approval_of_a_request_that_cannot_be_met_names_both_dates_to_sales(self):
        order, _review, _later = self.approved_infeasible()

        note = order.message_ids.filtered(lambda message: "instead of" in (message.body or ""))[:1]

        self.assertTrue(note)
        self.assertEqual(note.partner_ids, order.user_id.partner_id)

    def test_approving_a_request_that_cannot_be_met_checks_its_date_again(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_INFEASIBLE, self.later(order))

        self.approve(review, IMPACT_INFEASIBLE, self.later(order, 3))

        self.assertEqual((review.status, review.earliest_date), ("pending", self.later(order, 3)))

    def test_a_check_from_an_earlier_day_is_checked_again(self):
        order = self.priority_order()
        self.check(order, IMPACT_SAFE)
        self.assertEqual(order.priority_next, "review")

        order.sudo().priority_checked_on = fields.Date.context_today(order) - timedelta(days=1)

        self.assertEqual((order.priority_stale, order.priority_next), (True, "check"))

    def test_a_check_with_no_day_is_checked_again(self):
        order = self.priority_order()
        self.check(order, IMPACT_SAFE)

        order.sudo().priority_checked_on = False

        self.assertEqual(order.priority_next, "check")

    def test_an_approval_keeps_its_check_from_an_earlier_day(self):
        order, _review, _later = self.approved_infeasible()

        order.sudo().priority_checked_on = fields.Date.context_today(order) - timedelta(days=1)

        self.assertEqual(order.priority_next, "accept")

    def test_a_refusal_from_an_earlier_day_is_checked_again(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_INFEASIBLE, self.later(order))
        review.decision_note = "The GC runs are full this week."
        review.with_user(self.lab_head).action_refuse()

        order.sudo().priority_checked_on = fields.Date.context_today(order) - timedelta(days=1)

        self.assertEqual(order.priority_next, "check")

    def test_a_review_keeps_its_check_from_an_earlier_day(self):
        order = self.priority_order()
        self.ask(order, IMPACT_SAFE)

        order.sudo().priority_checked_on = fields.Date.context_today(order) - timedelta(days=1)

        self.assertEqual((order.priority_stale, order.priority_next), (False, "wait"))

    def test_refusing_needs_a_note_to_sales(self):
        review = self.ask(self.priority_order(), IMPACT_SAFE)

        with self.assertRaisesRegex(UserError, "Write a note to Sales"):
            review.with_user(self.lab_head).action_refuse()

    def test_approving_a_review_whose_schedule_changed_shows_the_new_changes(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_SAFE)

        self.approve(review, IMPACT_RISK)

        self.assertEqual((review.status, review.impact), ("pending", IMPACT_RISK))

    def test_a_stale_approval_is_refused_and_checked_again(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_SAFE)
        self.approve(review, IMPACT_SAFE)

        with self.outcome(order, IMPACT_RISK):
            order.with_user(self.sales).action_accept_priority()

        self.assertEqual(order.priority_request, "requested")
        self.assertEqual((order.priority_impact, order.priority_review_status), (IMPACT_RISK, False))

    def test_changing_the_order_cancels_the_check_and_the_review(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_SAFE)

        order.write({"requested_date": assert_instance(order.requested_date, date) - timedelta(days=1)})

        self.assertEqual(review.status, "cancelled")
        self.assertEqual((order.priority_impact, order.priority_next), (False, "check"))

    def test_cancelling_the_order_cancels_a_waiting_review(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_SAFE)

        order.with_user(self.sales).action_sales_cancel()

        self.assertEqual(review.status, "cancelled")

    def test_declining_after_approval_removes_the_surcharge_and_moves_nothing(self):
        order = self.priority_order()
        review = self.ask(order, IMPACT_SAFE)
        self.approve(review, IMPACT_SAFE)
        bookings = self.env["medilab.machine.booking"].search_count([])

        order.with_user(self.sales).action_decline_priority()

        self.assertEqual(order.priority_request, "declined")
        self.assertFalse(order._priority_surcharge_lines())
        self.assertEqual(self.env["medilab.machine.booking"].search_count([]), bookings)

    def test_sales_reads_no_review(self):
        review = self.ask(self.priority_order(), IMPACT_SAFE)

        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            review.with_user(self.sales).check_access("read")
        with self.assertRaises(AccessError):
            self.env[MODEL_PRIORITY_REVIEW_MOVE].with_user(self.sales).search([])

    def test_only_the_head_of_laboratory_decides(self):
        review = self.ask(self.priority_order(), IMPACT_SAFE)

        with self.assertRaises(AccessError):
            review.with_user(self.sales).action_approve()
