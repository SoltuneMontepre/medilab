from odoo.fields import Command
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as


@tagged("post_install", "-at_install")
class TestDemoSubcontractedWays(TransactionCase):
    """Công ty TNHH Môi trường Khoa học & Công nghệ Giang Sơn tests lead, cadmium, coliforms and E. coli in water with methods the
    laboratory runs in-house, so a test the customer accepted on the default way of its method can be outsourced."""

    def way(self, name):
        return reference_as(self.env[MODEL_PARAMETER_METHOD], f"sol_demo.demo_parameter_method_{name}")

    def sample_type(self, name):
        return reference_as(self.env[MODEL_SAMPLE_TYPE], f"sol_demo.demo_sample_type_{name}")

    def sample_test(self, sample_type, parameter, accepted=None):
        """A sample test of the parameter on the sample type, kept to the way the customer accepted when one is given."""
        ways = {"parameter_method_id": accepted.id, "accepted_method_id": accepted.id} if accepted else {}
        request = self.env[MODEL_TEST_REQUEST].create(
            {
                "customer_id": self.env.ref("sol_demo.demo_customer_green_farm").id,
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": "Nước máy sau bể chứa, điểm lấy BC-99",
                            "sample_type_id": self.sample_type(sample_type).id,
                            "physical_state": "liquid",
                            "test_ids": [Command.create({"parameter_id": parameter.id, **ways})],
                        }
                    )
                ],
            }
        )
        return request.sample_ids.test_ids

    def test_a_test_accepted_on_the_default_way_has_the_subcontracted_way_of_its_method(self):
        for sample_type, default, subcontracted in (
            ("domestic_water", "lead_aas", "lead_aas_subcontracted"),
            ("bottled_water", "cadmium_icpoes", "cadmium_subcontracted"),
            ("bottled_water", "coliforms_membrane", "coliforms_subcontracted"),
            ("bottled_water", "e_coli_membrane", "e_coli_subcontracted"),
        ):
            with self.subTest(sample_type=sample_type, way=default):
                accepted = self.way(default)
                self.assertEqual(accepted.parameter_id._default_way(self.sample_type(sample_type)), accepted)

                test = self.sample_test(sample_type, accepted.parameter_id, accepted)

                self.assertEqual(test.outsourcing_method_ids, self.way(subcontracted))

    def test_a_domestic_water_cadmium_test_accepted_by_gf_aas_has_no_way_to_be_outsourced_by(self):
        accepted = self.way("cadmium_aas")

        test = self.sample_test("domestic_water", accepted.parameter_id, accepted)

        self.assertEqual(test.subcontracted_method_ids, self.way("cadmium_subcontracted"))
        self.assertFalse(test.outsourcing_method_ids)

    def test_a_lead_test_without_an_accepted_way_is_offered_the_gf_aas_way(self):
        test = self.sample_test("domestic_water", self.way("lead_aas").parameter_id)

        self.assertEqual(test.outsourcing_method_ids, self.way("lead_aas_subcontracted"))

    def test_orders_are_still_offered_the_in_house_ways(self):
        for sample_type, names in (
            ("domestic_water", ("lead_aas", "coliforms_membrane", "e_coli_membrane")),
            ("bottled_water", ("cadmium_icpoes", "coliforms_membrane", "e_coli_membrane")),
        ):
            water = self.sample_type(sample_type)
            for name in names:
                with self.subTest(sample_type=sample_type, way=name):
                    parameter = self.way(name).parameter_id

                    self.assertFalse(parameter._default_way(water).subcontractor_id)
                    self.assertFalse(parameter._offered_ways(water).filtered("subcontractor_id"))
