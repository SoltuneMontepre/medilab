from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import SQL

from .plan_proposals import PlanProposesOnly
from .plan_revision_case import AFTERNOON, TUESDAY, WEDNESDAY, PlanRevisionCase
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_AUTHORIZATION


@freeze_time(TUESDAY)
@tagged("post_install", "-at_install")
class TestRevisionApplyChecks(PlanProposesOnly, PlanRevisionCase):
    """With the tester's OverTime on Wednesday evening, urgent X's revision moves Z and Y later the same day."""

    def setUp(self):
        super().setUp()
        self.urgent_arrives()
        self.record_overtime()
        self.revision = self.open_revision()
        self.assertEqual((self.z.starts_at, self.y.starts_at), (WEDNESDAY, AFTERNOON))

    def test_a_tester_no_longer_authorized_applies_nothing_and_replaces_the_revision(self):
        # The Lab Head removes the authorization in a transaction the recalculation has not followed yet, as when it
        # commits while the head approves.
        self.env.flush_all()
        self.env.cr.execute(
            SQL(
                "DELETE FROM medilab_parameter_authorization WHERE person_id = %s AND parameter_id = %s",
                self.tester.id,
                self.parameter.id,
            )
        )
        self.env.invalidate_all()

        action = self.revision.with_user(self.head.user_id).action_approve()

        assert isinstance(action, dict)
        self.assertEqual(action["params"]["type"], "warning")
        self.assertEqual((self.z.starts_at, self.y.starts_at), (WEDNESDAY, AFTERNOON))
        self.assertEqual(self.revision.status, "cancelled")

    def test_removing_an_authorization_recalculates_the_plan_and_drops_the_revision(self):
        self.env[MODEL_PARAMETER_AUTHORIZATION].search(
            [("person_id", "=", self.tester.id), ("parameter_id", "=", self.parameter.id)]
        ).unlink()

        self.assertEqual(self.revision.status, "cancelled")
        with self.assertRaises(UserError):
            self.revision.with_user(self.head.user_id).action_approve()
        self.assertEqual((self.z.starts_at, self.y.starts_at), (WEDNESDAY, AFTERNOON))

    def test_a_booking_moved_after_the_revision_applies_nothing_and_replaces_the_revision(self):
        moved = WEDNESDAY.replace(hour=13)
        self.y._set({"starts_at": moved, "ends_at": moved + (self.y.ends_at - self.y.starts_at)})

        action = self.revision.with_user(self.head.user_id).action_approve()

        assert isinstance(action, dict)
        self.assertEqual(action["params"]["type"], "warning")
        self.assertEqual(self.y.starts_at, moved)
        self.assertEqual(self.revision.status, "cancelled")
