from odoo.tests import tagged

from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TYPE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

MASTER_DATA_MENUS = (
    "menu_master_data_parameters",
    "menu_master_data_sample_types",
    "menu_master_data_methods",
    "menu_master_data_units",
    "menu_master_data_legal",
)


@tagged("post_install", "-at_install")
class TestSampleTypeSampling(MasterDataCase):
    """A sample type does not state an amount of its own: it lists what each method needs of it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sample_type = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Bottled water", "code": "LM-SAMPLING"})

    def form_fields(self):
        view = self.env[MODEL_SAMPLE_TYPE].get_view(self.env.ref("sol_laboratory.view_medilab_sample_type_form").id)
        return set(view["models"][MODEL_SAMPLE_TYPE])

    def test_a_sample_type_has_no_minimum_amount(self):
        fields = self.env[MODEL_SAMPLE_TYPE]._fields

        self.assertNotIn("minimum_quantity", fields)
        self.assertNotIn("minimum_quantity_unit_id", fields)
        self.assertNotIn("minimum_quantity", self.form_fields())

    def test_the_form_lists_the_sampling_requirements_of_the_methods(self):
        requirement = self.require_sampling(self.method, self.sample_type, amount=500, container_type="PE bottle")

        self.assertEqual(self.sample_type.sampling_requirement_ids, requirement)
        self.assertIn("sampling_requirement_ids", self.form_fields())
        self.assertTrue(self.env[MODEL_SAMPLE_TYPE]._fields["sampling_requirement_ids"].inverse_name)

    def test_master_data_is_grouped_into_catalogs_and_the_single_catalog_menu_is_gone(self):
        root = self.env.ref("sol_laboratory.menu_master_data_root")

        menus = self.env["ir.ui.menu"]
        self.assertFalse(self.env.ref("sol_laboratory.menu_master_data_catalog", raise_if_not_found=False))
        for name in MASTER_DATA_MENUS:
            with self.subTest(menu=name):
                self.assertEqual(reference_as(menus, f"sol_laboratory.{name}").parent_id, root)
