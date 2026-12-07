from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_PORTION
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_PORTION_READER_GROUPS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SamplePortionsBase
else:
    SamplePortionsBase = object


# Mẫu: the portions the laboratory splits the sample into for the departments that test it.
class SamplePortions(models.Model, SamplePortionsBase):
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # Portions the laboratory split the sample into; empty for a sample tested whole.
        portion_ids = fields.One2many(
            MODEL_SAMPLE_PORTION, "sample_id", string="Portions", groups=SAMPLE_PORTION_READER_GROUPS
        )

    @api.model
    def _search_by_label(self, code):
        """The sample of a scanned lab code or portion code, as the person may read it, and the portion scanned."""
        code = (code or "").strip()
        portion = self.env[MODEL_SAMPLE_PORTION].sudo().search([("code", "=", code)], limit=1)
        domain = Domain("id", "=", portion.sample_id.id) if portion else Domain("code", "=", code)
        return self.search(domain, limit=1), portion
