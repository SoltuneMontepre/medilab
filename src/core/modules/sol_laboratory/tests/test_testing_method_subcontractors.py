from odoo.tests import tagged

from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD, MODEL_SUBCONTRACTOR


@tagged("post_install", "-at_install")
class TestTestingMethodSubcontractors(MasterDataCase):
    """A testing method lists the subcontractors that test a parameter by it."""

    def test_a_method_tested_in_house_only_lists_no_subcontractor(self):
        self.assertFalse(self.method.subcontractor_ids)

    def test_a_method_lists_the_subcontractor_of_its_subcontracted_way(self):
        northern = self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Lab"})
        self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": self.method.id, "subcontractor_id": northern.id}
        )
        self.method.invalidate_recordset(["subcontractor_ids"])

        self.assertEqual(self.method.subcontractor_ids, northern)
