from freezegun import freeze_time

from odoo.tests import tagged

from .dispatch_case import DispatchCase
from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH


@tagged("post_install", "-at_install")
@freeze_time("2026-10-14")
class TestDispatchOverview(DispatchCase):
    """The portal home shows a subcontractor's person the work on their own dispatches."""

    def overview(self, user=None):
        user = user or self.northern_user
        return self.env[MODEL_SUBCONTRACT_DISPATCH].with_user(user)._portal_overview(user)

    def test_a_sent_dispatch_awaits_receipt_only_for_its_subcontractor(self):
        dispatch = self.send_dispatch(self.outsource())

        northern = self.overview()
        southern = self.overview(self.southern_user)

        self.assertEqual(northern["awaiting"].ids, dispatch.ids)
        self.assertEqual(northern["count"], 1)
        self.assertFalse(northern["due"])
        self.assertFalse(northern["overdue"])
        self.assertFalse(southern["awaiting"])
        self.assertEqual(southern["count"], 0)

    def test_a_received_dispatch_is_due_until_its_result_is_entered(self):
        dispatch = self.receive_dispatch(self.outsource())

        due = self.overview()["due"]
        self.assertEqual([(row["dispatch"], row["open"], row["overdue"]) for row in due], [(dispatch, 1, False)])

        self.enter_on_portal(dispatch, "7")
        self.assertFalse(self.overview()["due"])

    def test_a_rejected_result_is_due_again_with_the_head_reason(self):
        dispatch = self.receive_dispatch(self.outsource())
        result = self.enter_on_portal(dispatch, "7")
        self.as_person(result, self.head).action_reject("The blank was contaminated; measure it again.")

        overview = self.overview()

        self.assertEqual([row["dispatch"] for row in overview["due"]], [dispatch])
        self.assertEqual(
            [(row["test"], row["result"], row["reason"]) for row in overview["rejected"]],
            [(self.test, result, "The blank was contaminated; measure it again.")],
        )
        self.assertFalse(self.overview(self.southern_user)["rejected"])

    def test_a_dispatch_past_its_expected_date_is_overdue(self):
        dispatch = self.receive_dispatch(self.outsource())

        with freeze_time("2026-10-17"):
            overview = self.overview()

        self.assertEqual(overview["overdue"], dispatch)
        self.assertTrue(overview["due"][0]["overdue"])
