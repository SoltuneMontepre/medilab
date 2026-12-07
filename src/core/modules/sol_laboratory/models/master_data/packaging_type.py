from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PACKAGING_TYPE,
    MODEL_PERMISSION_MIXIN,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_packaging_type as PackagingTypeBase
else:
    PackagingTypeBase = object


# Loại Bao Bì
class PackagingType(models.Model, PackagingTypeBase):
    _name = MODEL_PACKAGING_TYPE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_ARCHIVE_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Packaging Type"
    _order = "sequence, id"
    _permission_actions = ("create", "edit", "archive", "delete")

    if not TYPE_CHECKING:
        # Name of the packaging in each language, such as Bottle.
        name = fields.Char(required=True, translate=True)
        # Order in the list staff choose from.
        sequence = fields.Integer(default=10)
        # False once archived; an archived type is no longer offered but stays on the records that use it.
        active = fields.Boolean(default=True)

    def _check_unused(self, archiving):
        # An archived type stays on the records that use it, so only deleting one in use is refused.
        if not archiving:
            super()._check_unused(archiving)

    @api.model
    def _mobile_values(self):
        """The active packaging types as Medilab Mobile offers them, in the list's order and the person's language."""
        return [{"id": packaging.id, "name": packaging.name} for packaging in self.search([])]
