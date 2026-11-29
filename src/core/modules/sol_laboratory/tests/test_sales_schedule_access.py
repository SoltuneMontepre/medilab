from datetime import datetime

from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .plan_revision_case import TUESDAY, PlanRevisionCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PLAN_REVISION,
    MODEL_PLAN_REVISION_MOVE,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REQUEST,
)

# Sales reads sample tests and test requests; a role set up before reads plan revisions too.
SALES_PERMISSIONS = ("sample_test.read.all", "test_request.read.all")
REVISION_PERMISSIONS = ("plan_revision.read.all", "plan_revision_move.read.all")
SCHEDULE_FIELDS = ("machine_id", "person_id", "starts_at", "ends_at", "previous_starts_at", "previous_machine_id")


@freeze_time(TUESDAY)
@tagged("post_install", "-at_install")
class TestSalesScheduleAccess(PlanRevisionCase):
    """Urgent X's revision holds back the moves of Z and Y, which wait for their customers' agreement."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sales = cls.create_person("Vo Thi Sales", login="sales.vo", permissions=SALES_PERMISSIONS)

    def setUp(self):
        super().setUp()
        self.x_test, _booking = self.urgent_arrives()
        self.revision = self.open_revision()
        self.held = self.revision.move_ids.filtered(lambda move: move.status == "held_back")
        self.assertTrue(self.held, "Precondition: moves wait for the customers' agreement")

    def test_sales_sees_on_the_request_how_many_tests_wait_and_until_when(self):
        request = (
            self.env[MODEL_TEST_REQUEST].with_user(self.sales.user_id).browse(self.z_test.sample_id.request_id.ids)
        )

        values = request.read(["waiting_agreement_count", "waiting_agreement_day"])[0]

        ends = self.held.filtered(lambda move: move.booking_id == self.z).ends_at
        assert isinstance(ends, datetime)
        self.assertEqual(values["waiting_agreement_count"], 1)
        self.assertEqual(values["waiting_agreement_day"], ends.date())

    def test_sales_reads_no_plan_revision(self):
        for model in (MODEL_PLAN_REVISION, MODEL_PLAN_REVISION_MOVE):
            with self.subTest(model=model), self.assertRaises(AccessError):
                self.env[model].with_user(self.sales.user_id).search_read([], ["status"])

    def test_a_role_that_reads_plan_revisions_reads_no_machine_tester_or_time(self):
        self.grant(self.sales, *REVISION_PERMISSIONS)
        moves = self.env[MODEL_PLAN_REVISION_MOVE].with_user(self.sales.user_id)

        for field in SCHEDULE_FIELDS:
            with self.subTest(field=field), self.assertRaises(AccessError):
                moves.search_read([("revision_id", "=", self.revision.id)], [field])
        with self.assertRaises(AccessError):
            self.env[MODEL_PLAN_REVISION].with_user(self.sales.user_id).browse(self.revision.ids).read(["reason"])
        # Moves are listed in the order of their new start, which such a role does not read.
        with self.assertRaises(AccessError):
            moves.search_read([("revision_id", "=", self.revision.id)], ["status"])

    def test_the_head_still_reads_the_moves(self):
        values = self.revision.move_ids.with_user(self.head.user_id).read(list(SCHEDULE_FIELDS))

        self.assertTrue(all(value["starts_at"] for value in values))

    def test_sales_reads_the_tests_of_the_request(self):
        test = self.env[MODEL_SAMPLE_TEST].with_user(self.sales.user_id).browse(self.z_test.ids)

        self.assertEqual(test.read(["status"])[0]["status"], "assigned")
