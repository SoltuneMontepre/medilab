from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import format_date, format_list

from odoo.addons.sol_commerce.constants.models import (
    MODEL_PRODUCT_TEMPLATE,
    MODEL_SERVICE_PACKAGE,
    MODEL_SERVICE_PACKAGE_LINE,
    MODEL_TAX,
    MODEL_VND_MIXIN,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_REGULATION,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_service_package as ServicePackageBase
else:
    ServicePackageBase = object


# Gói Dịch Vụ
class ServicePackage(models.Model, ServicePackageBase):
    _name = MODEL_SERVICE_PACKAGE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_ARCHIVE_MIXIN, MODEL_VND_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Service Package"
    _order = "code"
    _rec_names_search = ("name", "code")
    _audit_children = ("line_ids",)

    if not TYPE_CHECKING:
        # Short unique code of the package.
        code = fields.Char(required=True, copy=False, index="trigram")
        # Package name in each language.
        name = fields.Char(required=True, translate=True, index="trigram")
        # The regulation the package follows: it holds only parameters the regulation limits, and its samples are
        # compared with it.
        regulation_id = fields.Many2one(MODEL_REGULATION, required=True, ondelete="restrict", index=True)
        # The sample types on which the regulation limits every parameter of the package; the package is ordered on
        # these.
        sample_type_ids = fields.Many2many(
            MODEL_SAMPLE_TYPE,
            "medilab_service_package_sample_type_rel",
            "package_id",
            "sample_type_id",
            string="Sample Types",
            compute="_compute_sample_type_ids",
            store=True,
        )
        # The parameters the regulation limits, which the package can hold.
        limited_parameter_ids = fields.Many2many(MODEL_TEST_PARAMETER, compute="_compute_limited_parameter_ids")
        # Why the package is not sold because of its regulation; empty while the regulation is in force.
        regulation_notice = fields.Char(compute="_compute_regulation_notice")
        # The sum of the parameters' prices in force today times their quantities, excluding VAT.
        list_price = fields.Monetary(string="Price Today", compute="_compute_list_price", store=True)
        # The tax added to the price on quotations and invoices.
        tax_id = fields.Many2one(MODEL_TAX, required=True, ondelete="restrict", index=True)
        # False when the package is archived and no longer offered.
        active = fields.Boolean(default=True)
        # Parameters in the package.
        line_ids = fields.One2many(MODEL_SERVICE_PACKAGE_LINE, "package_id", string="Parameters")

    _code_unique = models.Constraint("UNIQUE(code)", "The code of a service package must be unique.")

    @api.depends(
        "line_ids.quantity", "line_ids.parameter_id.price_ids.list_price", "line_ids.parameter_id.price_ids.active"
    )
    def _compute_list_price(self):
        for package in self:
            package.list_price = sum(
                line.quantity * line.parameter_id.price_ids[:1].list_price for line in package.line_ids
            )

    @api.depends(
        "regulation_id.limit_ids.parameter_id", "regulation_id.limit_ids.sample_type_id", "line_ids.parameter_id"
    )
    def _compute_sample_type_ids(self):
        for package in self:
            parameters = package.line_ids.parameter_id
            limits = package.regulation_id.limit_ids
            package.sample_type_ids = limits.sample_type_id.filtered(
                lambda sample_type, parameters=parameters, limits=limits: bool(
                    parameters
                    and parameters <= limits.filtered(lambda limit: limit.sample_type_id == sample_type).parameter_id
                )
            )

    @api.depends("regulation_id.limit_ids.parameter_id")
    def _compute_limited_parameter_ids(self):
        for package in self:
            package.limited_parameter_ids = package.regulation_id.limit_ids.parameter_id

    @api.depends("regulation_id.active", "regulation_id.valid_from", "regulation_id.valid_until")
    def _compute_regulation_notice(self):
        for package in self:
            package.regulation_notice = package._regulation_refusal()

    def _regulation_refusal(self):
        """Why the package's regulation keeps it out of the catalog today, or False while the regulation is in force."""
        self.ensure_one()
        regulation = self.regulation_id
        if not regulation:
            return self.env._("The package follows no regulation, so it is not sold until it has one.")
        today = self.env[MODEL_SAMPLE]._company_today()
        if not regulation.active:
            return self.env._("%s is archived, so the package is not sold.", regulation.code)
        if regulation.valid_from and regulation.valid_from > today:
            return self.env._(
                "%(regulation)s is not in force yet: it applies from %(day)s. The package is not sold until then.",
                regulation=regulation.code,
                day=format_date(self.env, regulation.valid_from),
            )
        if regulation._expired(today):
            return self.env._(
                "%(regulation)s is no longer in force: its last valid day was %(day)s. The package is not sold until "
                "it follows a regulation in force.",
                regulation=regulation.code,
                day=format_date(self.env, regulation.valid_until),
            )
        return False

    @api.constrains("regulation_id", "line_ids")
    def _check_regulation_limits(self):
        """Refuse a package holding a parameter its regulation does not limit, or one no sample type of the regulation
        can be ordered on."""
        for package in self:
            parameters = package.line_ids.parameter_id
            if not parameters:
                continue
            unlimited = parameters - package.regulation_id.limit_ids.parameter_id
            if unlimited:
                raise ValidationError(
                    self.env._(
                        "%(regulation)s sets no limit for these parameters, so the package cannot hold them: "
                        "%(parameters)s",
                        regulation=package.regulation_id.code,
                        parameters=format_list(self.env, unlimited.mapped("display_name")),
                    )
                )
            if not package.sample_type_ids:
                raise ValidationError(
                    self.env._(
                        "%s limits these parameters on different sample types, so no sample type covers the whole "
                        "package.",
                        package.regulation_id.code,
                    )
                )
            if not any(
                all(sample_type in parameter.sample_type_ids for parameter in parameters)
                for sample_type in package.sample_type_ids
            ):
                raise ValidationError(
                    self.env._(
                        "The laboratory has no way of testing every parameter of the package on a sample type of "
                        "%(regulation)s (%(sample_types)s).",
                        regulation=package.regulation_id.code,
                        sample_types=format_list(self.env, package.sample_type_ids.mapped("display_name")),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        packages = super().create(vals_list)
        packages._sync_catalog_product()
        return packages

    def write(self, vals):
        if vals.get("active") is False:
            products = self._catalog_products()
            products._refuse_if_on_open_orders()
            products.write({"sale_ok": False})
        result = super().write(vals)
        if not self.env.context.get("medilab_skip_catalog_product"):
            self._sync_catalog_product()
        return result

    def _price_on(self, date, parameters=None):
        """Return the price of the package on the date: its parameters' prices times their quantities. Parameters,
        a mapping of parameter to quantity, replaces the package's own when the customer changed them."""
        self.ensure_one()
        if parameters is None:
            parameters = {line.parameter_id: line.quantity for line in self.line_ids}
        return sum(quantity * parameter.price_ids[:1]._price_on(date) for parameter, quantity in parameters.items())

    def _is_priced_on(self, date):
        """Whether every parameter of the package has a price on the date, so the package can be sold."""
        self.ensure_one()
        return bool(self.line_ids) and all(
            line.parameter_id.price_ids[:1]._is_priced_on(date) for line in self.line_ids
        )

    def _check_chosen_parameters(self, parameters):
        """Refuse a choice of parameters for the package that is empty, or holds a parameter outside the package or not
        for sale."""
        self.ensure_one()
        if not parameters:
            raise UserError(self.env._("A package keeps at least one parameter."))
        outside = parameters - self.line_ids.parameter_id
        if outside:
            raise UserError(
                self.env._(
                    "These parameters are not in %(package)s; order them on their own: %(parameters)s",
                    package=self.display_name,
                    parameters=format_list(self.env, outside.mapped("display_name")),
                )
            )
        sold = (
            self.env[MODEL_PRODUCT_TEMPLATE]
            .sudo()
            .search(Domain("parameter_id", "in", parameters.ids) & Domain("sale_ok", "=", True))
            .parameter_id
        )
        unsold = parameters - sold
        if unsold:
            raise UserError(
                self.env._("These parameters are not for sale today: %s", ", ".join(unsold.mapped("display_name")))
            )

    def _catalog_products(self):
        return self.env[MODEL_PRODUCT_TEMPLATE].sudo().search([("service_package_id", "in", self.ids)])

    def _sync_catalog_product(self):
        products = self.env[MODEL_PRODUCT_TEMPLATE]
        for package in self:
            products._sync_package_product(package)
