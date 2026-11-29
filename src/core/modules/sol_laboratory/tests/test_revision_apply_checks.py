from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .plan_revision_case import AFTERNOON, TUESDAY, WEDNESDAY, PlanRevisionCase
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_AUTHORIZATION


@freeze_time(TUESDAY)
@tagged("post_install", "-at_install")
class TestRevisionApplyChecks(PlanRevisionCase):
    """With the tester's OverTime on Wednesday evening, urgent X's revision moves Z and Y later the same day."""

    def setUp(self):
        super().setUp()
        self.urgent_arrives()
        self.record_overtime()
        self.revision = self.open_revision()
        self.assertEqual((self.z.starts_at, self.y.starts_at), (WEDNESDAY, AFTERNOON))

    def test_a_tester_no_longer_authorized_refuses_the_revision(self):
        self.env[MODEL_PARAMETER_AUTHORIZATION].search(
            [("person_id", "=", self.tester.id), ("parameter_id", "=", self.parameter.id)]
        ).unlink()

        with self.assertRaises(UserError):
            self.revision.with_user(self.head.user_id).action_approve()

        self.assertEqual((self.z.starts_at, self.y.starts_at), (WEDNESDAY, AFTERNOON))
        self.assertEqual(self.revision.status, "proposed")

    def test_a_booking_moved_after_the_revision_refuses_it(self):
        moved = WEDNESDAY.replace(hour=13)
        self.y._set({"starts_at": moved, "ends_at": moved + (self.y.ends_at - self.y.starts_at)})

        with self.assertRaises(UserError):
            self.revision.with_user(self.head.user_id).action_approve()

        self.assertEqual(self.y.starts_at, moved)
        self.assertEqual(self.revision.status, "proposed")
