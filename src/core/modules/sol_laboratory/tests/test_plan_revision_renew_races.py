from datetime import timedelta

from odoo.tests import tagged
from odoo.tools import SQL

from .cross_department_race_case import CrossDepartmentRaceCase
from .plan_proposals import PlanProposesOnly
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_PLAN_REVISION


@tagged("post_install", "-at_install")
class TestPlanRevisionRenewRaces(PlanProposesOnly, CrossDepartmentRaceCase):
    """Two recalculations of the first department each propose moving its scheduled booking to another day at the same
    time."""

    def setUp(self):
        super().setUp()
        self.committed(lambda env: self.booking_of(env, 0).with_user(self.user_ids[1]).action_approve())
        self.addCleanup(self.committed, self.remove_revisions)

    def remove_revisions(self, env):
        env.cr.execute(
            SQL(
                "DELETE FROM medilab_plan_revision_move WHERE revision_id IN "
                "(SELECT id FROM medilab_plan_revision WHERE department_id = %s)",
                self.department_id,
            )
        )
        env.cr.execute(SQL("DELETE FROM medilab_plan_revision WHERE department_id = %s", self.department_id))

    def renewing(self, days):
        def action(env):
            booking = self.booking_of(env, 0).sudo()
            slot = (
                booking.sample_test_id.parameter_method_id,
                booking.machine_id,
                booking.starts_at + timedelta(days=days),
                booking.ends_at - booking.starts_at,
            )
            department = env[MODEL_DEPARTMENT].browse(self.department_id)
            env[MODEL_PLAN_REVISION]._renew(department, [(booking, slot, "proposed")], "Urgent work needs the slot")

        return action

    def test_two_recalculations_at_once_leave_one_open_revision(self):
        self.race(self.renewing(1), self.renewing(2), MODEL_PLAN_REVISION, "_renew", lambda _revisions, _args: True)

        open_revisions = self.committed(
            lambda env: (
                env[MODEL_PLAN_REVISION]
                .sudo()
                .search_count([("department_id", "=", self.department_id), ("status", "=", "proposed")])
            )
        )
        self.assertEqual(open_revisions, 1, self.race_evidence)
