from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD_SAMPLE_TYPE, MODEL_SAMPLING_REQUIREMENT


@tagged("post_install", "-at_install")
class TestDemoSamplingRequirements(TransactionCase):
    def test_every_orderable_method_and_sample_type_of_the_demo_states_its_sampling_requirement(self):
        stated = {
            (requirement.method_id, requirement.sample_type_id)
            for requirement in self.env[MODEL_SAMPLING_REQUIREMENT].search([])
        }
        applicable = self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].search([("parameter_method_id.active", "=", True)])

        missing = sorted(
            f"{way.parameter_method_id.method_id.code} on {way.sample_type_id.name}"
            for way in applicable
            if (way.parameter_method_id.method_id, way.sample_type_id) not in stated
        )

        self.assertFalse(missing, "\n".join(missing))
