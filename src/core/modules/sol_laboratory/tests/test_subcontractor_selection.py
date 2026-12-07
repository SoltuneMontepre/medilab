from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD, MODEL_SUBCONTRACTOR

ONE_DAY = timedelta(days=1)
ONE_YEAR = timedelta(days=365)


@tagged("post_install", "-at_install")
class TestSubcontractorSelection(MasterDataCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env[MODEL_SUBCONTRACTOR])
        cls.accredited, cls.expired, cls.unlimited, cls.archived = cls.env[MODEL_SUBCONTRACTOR].create(
            [
                {"name": "Northern Testing Laboratory", "accreditation_expiry": cls.today + ONE_YEAR},
                {"name": "Coastal Analytical Services", "accreditation_expiry": cls.today - ONE_DAY},
                {"name": "Southern Microbiology Centre"},
                {"name": "Mekong Food Testing", "active": False},
            ]
        )

    def choose(self, subcontractor):
        return self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": self.parameter.id,
                "method_id": self.method.id,
                "subcontractor_id": subcontractor.id,
            }
        )

    def offered(self):
        # The Ways of Testing list shows archived pairs too, so its rows search subcontractors without the active test.
        field = self.env[MODEL_PARAMETER_METHOD].fields_get(["subcontractor_id"], ["domain"])["subcontractor_id"]
        return self.env[MODEL_SUBCONTRACTOR].with_context(active_test=False).search(field["domain"])

    def test_a_subcontractor_in_use_can_be_chosen_whatever_its_recorded_accreditation_expiry(self):
        for subcontractor in (self.accredited, self.expired, self.unlimited):
            with self.subTest(subcontractor=subcontractor.name):
                self.assertEqual(self.choose(subcontractor).subcontractor_id, subcontractor)

    def test_a_subcontractor_lists_the_parameters_it_tests(self):
        cadmium = self.create_parameter("Cadmium (Cd)", self.group)
        lead = self.choose(self.accredited)
        archived = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": cadmium.id, "method_id": self.method.id, "subcontractor_id": self.accredited.id}
        )
        archived.action_archive()

        self.assertEqual(self.accredited.parameter_method_ids, lead)
        self.assertEqual(self.accredited.parameter_method_ids.parameter_id, self.parameter)
        self.assertFalse(self.unlimited.parameter_method_ids)

    def test_archived_subcontractor_is_refused_with_a_message_naming_it(self):
        with self.assertRaises(ValidationError) as refusal:
            self.choose(self.archived)

        self.assertIn(self.archived.name, str(refusal.exception))

    def test_archived_subcontractor_cannot_replace_the_subcontractor_of_a_pair(self):
        pair = self.choose(self.accredited)

        with self.assertRaises(ValidationError):
            pair.write({"subcontractor_id": self.archived.id})
        self.assertEqual(pair.subcontractor_id, self.accredited)

    def test_selection_list_offers_every_active_subcontractor(self):
        offered = self.offered()

        self.assertTrue(self.accredited | self.expired | self.unlimited <= offered)
        self.assertNotIn(self.archived, offered)

    def test_restored_subcontractor_is_offered_again(self):
        self.archived.action_unarchive()

        self.assertIn(self.archived, self.offered())
