import re
from datetime import date, datetime, timedelta

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.orders import STATUS_CANCELLED, STATUS_COMPLETED, STATUS_CONFIRMED
from odoo.addons.sol_laboratory.constants.feasibility import ANSWER_NO, ANSWER_UNKNOWN, ANSWER_YES, IMPACT_INFEASIBLE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.scheduling_case import calibrated

MONDAY = datetime(2026, 10, 12, 8, 0)
ANSWER_FIELDS = ["can_perform", "can_perform_reason", "in_time", "in_time_reason", "unmarked_tests"]
# A time of day, which Sales never reads in an answer.
TIME_OF_DAY = re.compile(r"\b\d{1,2}:\d{2}\b")


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOrderFeasibility(OrderCase):
    """AAS 1 runs lead and cadmium in 40 minutes; the chemist may test both. An order of lead on one bottled water
    sample, picked up on Monday."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.machine = cls.env[MODEL_MACHINE].create(calibrated({"code": "AAS-1", "name": "AAS 1"}))
        cls.env[MODEL_MACHINE_METHOD].create(
            {"machine_id": cls.machine.id, "method_id": cls.method.id, "duration_minutes": 40}
        )
        cls.chemist = cls.env[MODEL_PERSON].create(
            {"name": "Nguyen Van Hoa", "login": "chemist.feasibility", "department_id": cls.department.id, "tz": "UTC"}
        )
        cls.env[MODEL_PARAMETER_AUTHORIZATION].create(
            [{"person_id": cls.chemist.id, "parameter_id": parameter.id} for parameter in (cls.parameter, cls.other)]
        )

    def order(self, requested=date(2026, 10, 30)):
        order = self.make_quotable_order()
        order.write({"expected_collection_date": date(2026, 10, 12), "requested_date": requested})
        return order

    def answers(self, order):
        order.invalidate_recordset(ANSWER_FIELDS)
        return order.with_user(self.sales).read(ANSWER_FIELDS)[0]

    def test_an_order_the_laboratory_can_do_by_its_date_is_yes_to_both(self):
        answers = self.answers(self.order())

        self.assertEqual((answers["can_perform"], answers["in_time"]), (ANSWER_YES, ANSWER_YES))
        self.assertEqual((answers["can_perform_reason"], answers["in_time_reason"]), (False, False))

    def test_no_machine_in_use_is_no_suitable_equipment(self):
        order = self.order()
        self.machine.status = "under_repair"

        answers = self.answers(order)

        self.assertEqual(answers["can_perform"], ANSWER_NO)
        self.assertIn("No suitable equipment at present", answers["can_perform_reason"])

    def test_nobody_authorized_is_a_test_that_cannot_be_performed_yet(self):
        order = self.order()
        self.env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", self.parameter.id)]).unlink()

        answers = self.answers(order)

        self.assertEqual(answers["can_perform"], ANSWER_NO)
        self.assertIn("A test cannot be performed yet", answers["can_perform_reason"])

    def test_an_order_without_a_pickup_day_is_not_yet_assessable(self):
        order = self.order()
        order.expected_collection_date = False

        answers = self.answers(order)

        self.assertEqual((answers["can_perform"], answers["in_time"]), (ANSWER_UNKNOWN, ANSWER_UNKNOWN))
        self.assertIn("pickup day", answers["can_perform_reason"])

    def test_a_package_whose_parameters_all_have_ways_is_assessable(self):
        order = self.make_quotable_order([(self.package_product, 1)])
        order.write({"expected_collection_date": date(2026, 10, 12), "requested_date": date(2026, 10, 30)})
        package_line = order.product_line_ids.filtered(lambda line: not line.linked_line_id)
        self.assertTrue(package_line._package_parts())
        self.assertTrue(all(part._resolved_ways() for part in package_line._package_parts()))

        answers = self.answers(order)

        self.assertFalse(order._incomplete())
        self.assertEqual((answers["can_perform"], answers["in_time"]), (ANSWER_YES, ANSWER_YES))

    def test_a_sent_quotation_answers_for_its_expected_return_date_which_the_answer_does_not_move(self):
        order = self.order()
        order.with_user(self.sales).action_send_quotation()
        committed = order.committed_date
        self.assertEqual(self.answers(order)["in_time"], ANSWER_YES)

        # Another test takes AAS 1 every working hour until after the internal due date.
        blocker = self.env[MODEL_MACHINE_BOOKING].create(
            {"machine_id": self.machine.id, "sample_test_id": self.make_lab_test().id}
        )
        blocker._set({"status": "scheduled", "starts_at": MONDAY, "ends_at": MONDAY + timedelta(days=30)})

        answers = self.answers(order)
        self.assertEqual(answers["in_time"], ANSWER_NO)
        self.assertIn("cannot finish before the promised date", answers["in_time_reason"])
        self.assertEqual(order.committed_date, committed)

    def test_an_order_past_its_quotation_answers_nothing_though_it_is_incomplete(self):
        # An order brought straight into confirmed, completed or cancelled keeps Odoo's draft state.
        for status in (STATUS_CONFIRMED, STATUS_COMPLETED, STATUS_CANCELLED):
            with self.subTest(status=status):
                order = self.make_order([(self.lead_product, 1)], status=status, user_id=self.sales.id)
                self.assertTrue(order._incomplete())

                answers = self.answers(order)

                self.assertEqual(
                    {name: answers[name] for name in ANSWER_FIELDS},
                    dict.fromkeys(ANSWER_FIELDS, False) | {"unmarked_tests": 0},
                )

    def test_the_answers_name_no_machine_parameter_tester_or_time(self):
        order = self.order(requested=date(2026, 10, 13))
        self.machine.status = "under_repair"

        answers = self.answers(order)

        text = " ".join(str(value) for value in answers.values())
        for name in (self.machine.name, self.machine.code, self.parameter.name, self.chemist.name, self.method.name):
            self.assertNotIn(name, text)
        self.assertFalse(TIME_OF_DAY.search(text), text)

    def test_a_portal_customer_reads_no_answer(self):
        order = self.order()

        with self.assertRaises(AccessError):
            order.with_user(self.portal).read(["can_perform"])

    def test_an_infeasible_priority_request_is_not_accepted_and_names_no_resource(self):
        order = self.order(requested=date(2026, 10, 12))
        self.machine.status = "under_repair"
        order.priority_request = "requested"

        order.with_user(self.sales).action_accept_priority()

        self.assertEqual((order.priority_request, order.priority_impact), ("requested", IMPACT_INFEASIBLE))
        message = assert_instance(order.with_user(self.sales).priority_outcome, str)
        for name in (self.parameter.name, self.pair.display_name, self.method.name, self.machine.name):
            self.assertNotIn(name, message)

    def test_a_priority_request_on_an_incomplete_order_is_refused_with_what_is_missing(self):
        order = self.order(requested=date(2026, 10, 13))
        order.expected_collection_date = False
        order.priority_request = "requested"

        with self.assertRaises(UserError) as refusal:
            order.with_user(self.sales).action_accept_priority()

        message = str(refusal.exception)
        self.assertEqual(message, order._incomplete())
        self.assertIn("pickup day", message)
        self.assertEqual(order.priority_request, "requested")

    def test_a_priority_order_picked_up_after_its_date_is_not_in_time(self):
        # The laboratory could finish on Monday, but the sample is only picked up on Thursday.
        order = self.order(requested=date(2026, 10, 16))
        order.expected_collection_date = date(2026, 10, 15)
        order.write({"priority_request": "accepted", "committed_date": date(2026, 10, 16)})

        answers = self.answers(order)

        self.assertEqual((answers["can_perform"], answers["in_time"]), (ANSWER_YES, ANSWER_NO))
        self.assertIn("cannot finish before the promised date", answers["in_time_reason"])

    def test_a_priority_request_is_checked_from_its_pickup(self):
        order = self.order(requested=date(2026, 10, 16))
        order.expected_collection_date = date(2026, 10, 15)
        order.priority_request = "requested"

        order.with_user(self.sales).action_accept_priority()

        self.assertIn("cannot return the results by", assert_instance(order.priority_outcome, str))
        self.assertEqual(order.priority_request, "requested")

    def test_the_timeline_finishes_testing_the_day_the_plan_does(self):
        order = self.order()
        testing = order._return_estimate()["testing"]
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        order.with_user(self.sales).action_confirm_order()
        request = order.sudo().test_request_id

        # The sample arrives as the estimate counts: by the start of the day after its pickup.
        with freeze_time(datetime(2026, 10, 13, 7, 55)):
            request.sample_ids.with_user(self.env.ref("sol_laboratory.person_administrator").user_id).action_receive(
                1, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
            )
            # Staff hand the sample over to the departments that test it, which receive it at once.
            request.sample_ids._mark_labels_printed()
            self.env["medilab.sample.handover"].create(
                [
                    {
                        "sample_id": sample.id,
                        "department_id": department.id,
                        "received_at": datetime(2026, 10, 13, 7, 55),
                    }
                    for sample in request.sample_ids
                    for department in sample._test_departments()
                ]
            )
            proposals = request.sample_ids.test_ids.booking_ids.filtered(lambda booking: booking.status == "proposed")

        ends = max(proposals.mapped("ends_at"), default=None)
        assert isinstance(ends, datetime)
        self.assertEqual(ends.date(), testing)

    def make_lab_test(self):
        """A lead test of another request, which holds the machine."""
        order = self.make_quotable_order()
        order.write({"expected_collection_date": date(2026, 10, 12), "requested_date": date(2026, 10, 30)})
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        order.with_user(self.sales).action_confirm_order()
        return order.sudo().test_request_id.sample_ids.test_ids[:1]

    def add_machine(self):
        """AAS 2, calibrated and linked to the lead method."""
        return self.env[MODEL_MACHINE].create(
            calibrated(
                {
                    "code": "AAS-2",
                    "name": "AAS 2",
                    "method_ids": [Command.create({"method_id": self.method.id, "duration_minutes": 40})],
                }
            )
        )

    def test_a_new_machine_answers_yes_at_once(self):
        order = self.order()
        self.machine.status = "under_repair"
        self.assertEqual(order.can_perform, ANSWER_NO)

        self.add_machine()

        self.assertEqual((order.can_perform, order.in_time), (ANSWER_YES, ANSWER_YES))

    def test_a_new_machine_brings_a_draft_expected_return_date_forward(self):
        blocker = self.env[MODEL_MACHINE_BOOKING].create(
            {"machine_id": self.machine.id, "sample_test_id": self.make_lab_test().id}
        )
        blocker._set({"status": "scheduled", "starts_at": MONDAY, "ends_at": MONDAY + timedelta(days=20)})
        order = self.order()
        later = order.committed_date
        assert isinstance(later, date)

        self.add_machine()

        self.assertLess(order.committed_date or later, later)
