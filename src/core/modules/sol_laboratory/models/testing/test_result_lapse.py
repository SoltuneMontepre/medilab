from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_ACCREDITATION_CERTIFICATE, MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultLapseBase
else:
    TestResultLapseBase = object


# Kết Quả Thử Nghiệm: a result entered while its test relies on a certificate whose renewal is pending records it.
class TestResultLapse(models.Model, TestResultLapseBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # The certificate whose renewal was pending when the result was entered; its report is held until a risk
        # assessment of the lapse is approved after it.
        lapsed_certificate_id = fields.Many2one(
            MODEL_ACCREDITATION_CERTIFICATE,
            string="Lapsed Certificate",
            readonly=True,
            copy=False,
            index="btree_not_null",
        )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any("lapsed_certificate_id" in vals for vals in vals_list):
            raise UserError(self.env._("The system records the lapsed certificate of a result."))
        results = super().create(vals_list)
        for result in results.sudo():
            lapsed = result.sample_test_id.lapsed_certificate_id
            if lapsed:
                result.lapsed_certificate_id = lapsed
        return results

    def write(self, vals):
        if "lapsed_certificate_id" in vals and not self.env.su:
            raise UserError(self.env._("The system records the lapsed certificate of a result."))
        return super().write(vals)
