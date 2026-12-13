from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST_OUTSOURCE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_SUBCONTRACT_DISPATCH_HANDOVER,
)

OUTSOURCE_BUTTON = 'name="action_open_outsource"'


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOutsourcingEntryPoints(DispatchCase):
    """The head outsources the suggested lead test from the Tests tab of its sample, and the draft dispatch to
    Northern, which takes six days to send results back, offers Send once nothing stops it being sent."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.northern_way.turnaround_days = 6
        cls.grant(cls.head, "sample.read.all")
        cls.grant(cls.tester, "sample.read.all")

    def sample_form(self, person):
        view = self.env.ref("sol_laboratory.view_medilab_sample_form")
        return self.as_person(self.env[MODEL_SAMPLE], person).get_view(view.id, "form")["arch"]

    def draft(self):
        return self.as_person(self.outsource(), self.head)

    def test_the_tests_tab_of_a_sample_offers_outsourcing_only_to_people_who_create_dispatches(self):
        self.assertIn(OUTSOURCE_BUTTON, self.sample_form(self.head))
        self.assertNotIn(OUTSOURCE_BUTTON, self.sample_form(self.tester))

    def test_outsourcing_from_the_tests_tab_opens_the_dialog_on_the_test_and_then_its_draft_dispatch(self):
        action = self.as_person(self.test, self.head).action_open_outsource()

        self.assertEqual(action["res_model"], MODEL_SAMPLE_TEST_OUTSOURCE)
        self.assertEqual(action["target"], "new")
        wizard = (
            self.as_person(self.env[MODEL_SAMPLE_TEST_OUTSOURCE], self.head)
            .with_context(action["context"])
            .create({"parameter_method_id": self.northern_way.id})
        )
        self.assertEqual(wizard.sample_test_id, self.test)
        opened = wizard.action_outsource()

        dispatch = self.env[MODEL_SUBCONTRACT_DISPATCH].browse(opened["res_id"])
        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual(dispatch.status, "draft")
        self.assertEqual(dispatch.sample_test_ids, self.test)

    def test_send_shows_once_the_dispatch_names_who_carries_it(self):
        dispatch = self.draft()

        self.assertFalse(dispatch.can_send)
        self.assertIn("sample delivery staff", dispatch.send_refusal)
        dispatch.courier_id = self.courier
        self.assertTrue(dispatch.can_send)
        self.assertFalse(dispatch.send_refusal)
        dispatch.action_send()

        self.assertEqual(dispatch.status, "sent")
        self.assertFalse(dispatch.can_send)
        self.assertFalse(dispatch.send_refusal)

    def test_a_dispatch_without_an_expected_date_says_so_instead_of_offering_send(self):
        self.northern_way.turnaround_days = 0
        dispatch = self.draft()
        dispatch.courier_id = self.courier

        self.assertFalse(dispatch.can_send)
        self.assertIn("expected back", dispatch.send_refusal)
        with self.assertRaisesRegex(UserError, "expected back"):
            dispatch.action_send()
        dispatch.expected_date = "2026-10-20"
        self.assertTrue(dispatch.can_send)

    def test_an_archived_default_contact_hides_send_and_hand_over(self):
        contact = self.env["res.partner"].create({"name": "Pham Van Duc", "parent_id": self.northern.partner_id.id})
        self.northern.contact_person_id = contact
        dispatch = self.draft()
        dispatch.courier_id = self.courier
        carried = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.courier).browse(dispatch.id)
        self.assertTrue(dispatch.can_send)
        self.assertTrue(carried.can_hand_over)

        contact.active = False
        self.env.invalidate_all()

        self.assertFalse(dispatch.can_send)
        self.assertIn("contact person", dispatch.send_refusal)
        self.assertFalse(carried.can_hand_over)
        with self.assertRaisesRegex(UserError, "contact person"):
            self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH_HANDOVER], self.courier).create(
                {"dispatch_id": dispatch.id}
            ).action_hand_over()
        self.assertEqual(dispatch.status, "draft")
