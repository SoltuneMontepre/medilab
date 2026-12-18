from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER_LINE

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order_line as SaleOrderLineAccreditationBase
else:
    SaleOrderLineAccreditationBase = object

ACCREDITED = "accredited"
SUBCONTRACTED = "subcontracted"
NOT_ACCREDITED = "not_accredited"


# Dòng Đơn Hàng: whether what the line orders is tested under the laboratory's accreditation, for Sales and the
# laboratory.
class SaleOrderLineAccreditation(models.Model, SaleOrderLineAccreditationBase):
    _inherit = MODEL_SALE_ORDER_LINE

    if not TYPE_CHECKING:
        # Accredited by the laboratory's own certificate, subcontracted under the subcontractor's contract, or not
        # accredited, which only Sales and the laboratory see; for a package, not accredited when one of its parameters
        # is not; empty until the line has a way and a sample type.
        accreditation = fields.Selection(
            [
                (ACCREDITED, "Accredited"),
                (SUBCONTRACTED, "Subcontracted"),
                (NOT_ACCREDITED, "Not accredited: waits for the Lab Head's unlock"),
            ],
            compute="_compute_accreditation",
            compute_sudo=True,
        )

    @api.depends(
        "product_id",
        "sample_type_id",
        "parameter_method_id",
        "linked_line_ids.parameter_method_id",
        "linked_line_ids.sample_type_id",
    )
    def _compute_accreditation(self):
        for line in self:
            if line._own_parameter():
                line.accreditation = line._way_accreditation()
                continue
            states = [part._way_accreditation() for part in line._package_parts()]
            if not states or not all(states):
                line.accreditation = False
                continue
            line.accreditation = NOT_ACCREDITED if NOT_ACCREDITED in states else ACCREDITED

    def _way_accreditation(self):
        """How the line's way of testing is covered on its sample type: an in-house way by a certificate of the
        laboratory, a subcontracted one by its contract; False without a way or sample type."""
        self.ensure_one()
        way = self.parameter_method_id or self._offered_default_way()
        if not way or not self.sample_type_id:
            return False
        if way.subcontractor_id:
            return SUBCONTRACTED
        return ACCREDITED if way._applicability(self.sample_type_id).is_accredited else NOT_ACCREDITED
