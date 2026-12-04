from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_commerce.constants.models import MODEL_SERVICE_PACKAGE, MODEL_SERVICE_PACKAGE_LINE
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_MIXIN, MODEL_PERMISSION_MIXIN, MODEL_TEST_PARAMETER

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_service_package_line as ServicePackageLineBase
else:
    ServicePackageLineBase = object


# Links a service package to a parameter it includes, with how many times.
class ServicePackageLine(models.Model, ServicePackageLineBase):
    _name = MODEL_SERVICE_PACKAGE_LINE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Service Package Line"
    _order = "package_id, id"

    if not TYPE_CHECKING:
        # The package.
        package_id = fields.Many2one(MODEL_SERVICE_PACKAGE, required=True, ondelete="cascade")
        # A parameter the package includes.
        parameter_id = fields.Many2one(MODEL_TEST_PARAMETER, required=True, ondelete="restrict", index=True)
        # How many times the package includes the parameter; at least 1.
        quantity = fields.Integer(required=True, default=1)

    _package_parameter_unique = models.Constraint(
        "UNIQUE(package_id, parameter_id)", "A package holds each parameter once; raise its quantity instead."
    )
    _quantity_positive = models.Constraint("CHECK(quantity >= 1)", "A package includes a parameter at least once.")

    @api.depends("package_id", "parameter_id")
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.package_id.name} – {line.parameter_id.name}"

    @api.model_create_multi
    def create(self, vals_list):
        # A parameter the package already holds, or that the batch repeats, raises one line's quantity instead.
        existing = {
            (line.package_id.id, line.parameter_id.id): line
            for line in self.search(
                Domain("package_id", "in", [vals.get("package_id") for vals in vals_list])
                & Domain("parameter_id", "in", [vals.get("parameter_id") for vals in vals_list])
            )
        }
        raised = self.browse()
        new = {}
        for vals in vals_list:
            key = (vals.get("package_id", False), vals.get("parameter_id", False))
            if key in existing:
                existing[key].quantity += vals.get("quantity", 1)
                raised |= existing[key]
            elif key in new:
                new[key]["quantity"] = new[key].get("quantity", 1) + vals.get("quantity", 1)
            else:
                new[key] = dict(vals)
        lines = raised | super().create(list(new.values()))
        lines.package_id._sync_catalog_product()
        return lines

    @api.constrains("package_id", "parameter_id")
    def _check_regulation_limits(self):
        self.package_id._check_regulation_limits()

    def write(self, vals):
        packages = self.package_id
        result = super().write(vals)
        (packages | self.package_id)._sync_catalog_product()
        return result

    def unlink(self):
        packages = self.package_id
        result = super().unlink()
        packages.exists()._sync_catalog_product()
        return result

    def _in_use_domain(self):
        # A line keeps its parameter in use while its package is active.
        return Domain("package_id.active", "=", True)
