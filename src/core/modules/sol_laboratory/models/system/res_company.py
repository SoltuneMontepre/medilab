from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_COMPANY
from odoo.addons.sol_laboratory.services.demo_watermark import stamp

if TYPE_CHECKING:
    from medilab_model_types import Model_res_company as ResCompanyBase
else:
    ResCompanyBase = object


# Công Ty
class ResCompany(models.Model, ResCompanyBase):
    _inherit = MODEL_RES_COMPANY

    if not TYPE_CHECKING:
        # True on the demo company: every PDF the laboratory prints carries the demo watermark.
        demo_watermark = fields.Boolean(copy=False)

    def _demo_watermarked(self, pdf):
        """The PDF with the demo watermark when the company prints it; the same PDF otherwise."""
        self.ensure_one()
        return stamp(pdf) if self.sudo().demo_watermark else pdf
