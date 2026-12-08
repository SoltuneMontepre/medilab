from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_sample_portions import SPLIT_SAMPLES
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_PORTION
from odoo.addons.sol_laboratory.services.model_lookup import reference_as


@tagged("post_install", "-at_install")
class TestDemoSamplePortions(TransactionCase):
    def test_demo_portions_keep_the_vietnamese_of_their_sampling_requirement(self):
        portions = self.env[MODEL_SAMPLE_PORTION]
        for name in SPLIT_SAMPLES:
            portions |= reference_as(self.env[MODEL_SAMPLE], f"sol_demo.demo_sample_{name}").portion_ids
        stated = portions.filtered("container_type")
        self.assertTrue(stated)
        for portion in stated:
            for field_name in ("container_type", "preservation"):
                self.assertNotEqual(
                    portion.with_context(lang="vi_VN")[field_name],
                    portion.with_context(lang="en_US")[field_name],
                    f"{portion.code} {field_name}",
                )
