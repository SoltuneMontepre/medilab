from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER_LINE

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order_line as SaleOrderLineAccreditationBase
else:
    SaleOrderLineAccreditationBase = object

ACCREDITED = "accredited"
SUBCONTRACTOR_ACCREDITED = "subcontractor"
NOT_ACCREDITED = "not_accredited"


# Dòng Đơn Hàng: whether what the line orders is tested under an accreditation, so Sales and the customer see it.
class SaleOrderLineAccreditation(models.Model, SaleOrderLineAccreditationBase):
    _inherit = MODEL_SALE_ORDER_LINE

    if not TYPE_CHECKING:
        # Accredited by the laboratory's own certificate, by the subcontractor that tests it, or not accredited; for a
        # package, not accredited when one of its parameters is not; empty until the line has a way and a sample type.
        accreditation = fields.Selection(
            [
                (ACCREDITED, "Accredited"),
                (SUBCONTRACTOR_ACCREDITED, "Accredited by subcontractor"),
                (NOT_ACCREDITED, "Not accredited"),
            ],
            compute="_compute_accreditation",
            compute_sudo=True,
        )
        # The parameters of a package that are not accredited, for the customer to read on the package's line.
        not_accredited_names = fields.Char(compute="_compute_accreditation", compute_sudo=True)

    @api.depends(
        "product_id",
        "sample_type_id",
        "parameter_method_id",
        "linked_line_ids.parameter_method_id",
        "linked_line_ids.sample_type_id",
    )
    def _compute_accreditation(self):
        for line in self:
            line.not_accredited_names = False
            if line._own_parameter():
                line.accreditation = line._way_accreditation()
                continue
            states = {part: part._way_accreditation() for part in line._package_parts()}
            if not states or not all(states.values()):
                line.accreditation = False
                continue
            missing = [part.product_id.name for part, state in states.items() if state == NOT_ACCREDITED]
            line.accreditation = NOT_ACCREDITED if missing else ACCREDITED
            line.not_accredited_names = ", ".join(missing) or False

    def _way_accreditation(self):
        """How the line's way of testing is accredited on its sample type: an in-house way by a certificate of the
        laboratory, a subcontracted one by the subcontractor's own accreditation; False without a way or sample type."""
        self.ensure_one()
        way = self.parameter_method_id or self._offered_default_way()
        if not way or not self.sample_type_id:
            return False
        subcontractor = way.subcontractor_id
        if subcontractor:
            accredited = subcontractor.accreditation_number and not subcontractor.accreditation_expired
            return SUBCONTRACTOR_ACCREDITED if accredited else NOT_ACCREDITED
        return ACCREDITED if way._applicability(self.sample_type_id).is_accredited else NOT_ACCREDITED
