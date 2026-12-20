from odoo.exceptions import UserError
from odoo.tests import tagged

from .result_case import ResultCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MEASUREMENT_UNIT


@tagged("post_install", "-at_install")
class TestUnitFactorLock(ResultCase):
    def test_the_factor_of_a_unit_a_result_uses_is_locked(self):
        spare = self.env[MODEL_MEASUREMENT_UNIT].create(
            {"name": "ng/kg", "category_id": self.category.id, "factor": 0.000001}
        )
        spare.factor = 0.000002
        result = self.enter()
        self.assertEqual(result.unit_id, self.unit)

        with self.assertRaisesRegex(UserError, "factor is locked"), self.env.cr.savepoint():
            self.unit.factor = 2

        self.unit.write({"name": "mg/g dry", "factor": self.unit.factor})
        self.assertEqual(self.unit.name, "mg/g dry")
