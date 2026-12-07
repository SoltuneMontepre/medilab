from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain

from odoo.addons.sol_commerce.constants.models import (
    MODEL_PRODUCT_TEMPLATE,
    MODEL_SALE_ORDER_LINE,
    MODEL_SERVICE_PACKAGE,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_PARAMETER_GROUP,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_product_template as ProductTemplateBase
else:
    ProductTemplateBase = object


# Sản Phẩm
class ProductTemplate(models.Model, ProductTemplateBase):
    _name = MODEL_PRODUCT_TEMPLATE
    _inherit = [MODEL_AUDIT_MIXIN, MODEL_PRODUCT_TEMPLATE]

    if not TYPE_CHECKING:
        # The parameter this product sells; empty for a package.
        parameter_id = fields.Many2one(MODEL_TEST_PARAMETER, ondelete="restrict", index=True)
        # The service package this product sells; empty for a parameter.
        service_package_id = fields.Many2one(MODEL_SERVICE_PACKAGE, ondelete="restrict", index=True)
        # The sample types the product can be ordered on: those a parameter has a way of testing for, or those a
        # package's regulation limits every one of its parameters on.
        orderable_sample_type_ids = fields.Many2many(
            MODEL_SAMPLE_TYPE,
            string="Orderable Sample Types",
            compute="_compute_orderable_sample_type_ids",
            search="_search_orderable_sample_type_ids",
        )

    _catalog_kind = models.Constraint(
        "CHECK(parameter_id IS NULL OR service_package_id IS NULL)",
        "A product sells a parameter or a package, not both.",
    )
    _parameter_unique = models.Constraint(
        "UNIQUE(parameter_id)", "A test parameter has only one product, archived products included."
    )
    _package_unique = models.Constraint(
        "UNIQUE(service_package_id)", "A service package has only one product, archived products included."
    )

    def _sold_parameters(self):
        """The parameter a parameter product sells, or the parameters a package product includes; none without a
        product. A customer is sold only the parameters of a package they can order on one of its sample types."""
        if not self:
            return self.env[MODEL_TEST_PARAMETER]
        self.ensure_one()
        template = self.sudo()
        package = template.service_package_id
        if template.parameter_id or not self.env.user.share:
            return template.parameter_id or package.line_ids.parameter_id
        return package.line_ids.parameter_id.filtered(
            lambda parameter: any(
                not parameter._order_refusal(sample_type) and parameter._offered_ways(sample_type)
                for sample_type in package.sample_type_ids
            )
        )

    def _customer_can_order(self):
        """Whether the current user may order the product: Sales always, a customer when it can be ordered on a sample
        type with ways they can order."""
        self.ensure_one()
        return not self.env.user.share or bool(self._orderable_sample_types())

    def _orderable_sample_types(self, partner=None):
        """The sample types the product can be ordered on, with a way of testing offered to the partner for every
        parameter it sells: a parameter's own sample types, or for a package those its regulation limits every one of
        its parameters on, and none while that regulation is not in force."""
        parameters = self._sold_parameters()
        if not parameters:
            return self.env[MODEL_SAMPLE_TYPE]
        package = self.sudo().service_package_id
        if package:
            candidates = package.sample_type_ids.browse() if package._regulation_refusal() else package.sample_type_ids
        else:
            candidates = parameters.sample_type_ids
        return candidates.filtered(
            lambda sample_type: (
                not any(
                    parameter._order_refusal(sample_type) or not parameter._offered_ways(sample_type, partner)
                    for parameter in parameters
                )
            )
        ).sorted("name")

    def _orderable_within(self, sample_type, partner=None):
        """Whether the product can be ordered on the sample type or one of its sub-types, as its catalog card offers
        them; always without a sample type."""
        self.ensure_one()
        if not sample_type:
            return True
        within = sample_type.search([("id", "child_of", sample_type.id)])
        return bool(self._orderable_sample_types(partner) & within)

    @api.depends(
        "parameter_id.sample_type_ids",
        "service_package_id.sample_type_ids",
        "service_package_id.line_ids.parameter_id.sample_type_ids",
    )
    def _compute_orderable_sample_type_ids(self):
        for template in self:
            template.orderable_sample_type_ids = template._orderable_sample_types()

    def _search_orderable_sample_type_ids(self, operator, value):
        if operator != "in":
            return NotImplemented
        wanted = self.env[MODEL_SAMPLE_TYPE].browse(value)
        candidates = (
            self.with_context(active_test=False)
            .sudo()
            .search(
                Domain("parameter_id.sample_type_ids", "in", wanted.ids)
                | Domain("service_package_id.sample_type_ids", "in", wanted.ids)
            )
        )
        orderable = candidates.filtered(lambda template: bool(template._orderable_sample_types() & wanted))
        return Domain("id", "in", orderable.ids)

    @api.model
    def _orderable_sample_types_of_catalog(self):
        """The sample types at least one parameter on sale can be ordered on."""
        parameters = self.sudo().search(self._catalog_domain()).parameter_id
        return parameters.sample_type_ids.sorted("name")

    def _in_use_domain(self):
        # Selling the product is what keeps the parameter or package from being archived.
        return Domain("sale_ok", "=", True)

    def _open_order_lines(self):
        return (
            self.env[MODEL_SALE_ORDER_LINE]
            .sudo()
            .search(
                Domain("product_id.product_tmpl_id", "in", self.ids)
                & Domain("order_id.order_status", "not in", ("cancelled", "completed"))
                & Domain("display_type", "=", False)
            )
        )

    def _refuse_if_on_open_orders(self):
        lines = self._open_order_lines()
        if not lines:
            return
        names = [name or "" for name in lines.order_id.mapped("display_name")]
        raise UserError(self.env._("This cannot be archived while these orders use it:\n%s", "\n".join(names)))

    def _sync_parameter_product(self, price):
        """Keep the parameter's product aligned with its catalog price."""
        self._sync_catalog_product(
            price.parameter_id,
            "parameter_id",
            price.parameter_id.name,
            price.list_price,
            price.parameter_id.active and price._is_priced_on(fields.Date.context_today(self)),
        )

    def _sync_package_product(self, package):
        """Keep the package's product aligned with the package price; a package is sold only while its regulation is in
        force."""
        offered = (
            package.active
            and package._is_priced_on(fields.Date.context_today(self))
            and not package._regulation_refusal()
        )
        self._sync_catalog_product(package, "service_package_id", package.name, package.list_price, offered)

    def _sync_catalog_product(self, owner, field_name, name, list_price, offered):
        product = self.sudo().search([(field_name, "=", owner.id)], limit=1)
        vals = {"name": name, "list_price": list_price, "sale_ok": bool(offered), field_name: owner.id}
        if product:
            current = product.read(list(vals), load="")[0]
            changed = {key: value for key, value in vals.items() if current[key] != value}
            product._copy_name_translations(owner)
            if not changed:
                return product
            product.write(changed)
        else:
            product = self.sudo().create(
                {**vals, "type": "service", "purchase_ok": False, "taxes_id": [Command.clear()]}
            )
            product._copy_name_translations(owner)
        product._refresh_draft_cart_prices()
        return product

    def _copy_name_translations(self, owner):
        """Give the product the name of its parameter or package in every installed language, so the cart and
        quotations show it in the customer's language."""
        for code, _name in self.env["res.lang"].get_installed():
            name = owner.with_context(lang=code).name
            if self.with_context(lang=code).name != name:
                self.with_context(lang=code).name = name

    def _refresh_draft_cart_prices(self):
        lines = (
            self.env[MODEL_SALE_ORDER_LINE]
            .sudo()
            .search(
                Domain("product_id.product_tmpl_id", "in", self.ids)
                & Domain("order_id.order_status", "=", "draft")
                & Domain("display_type", "=", False)
            )
        )
        lines._lock_catalog_price(skip_unpriced=True)

    @api.model
    def _catalog_domain(self, sample_type=None, group=None, name=None, price_min=None, price_max=None):
        domain = Domain("sale_ok", "=", True) & (
            Domain("parameter_id", "!=", False) | Domain("service_package_id", "!=", False)
        )
        if name:
            domain &= Domain("name", "ilike", name)
        if price_min not in (None, ""):
            domain &= Domain("list_price", ">=", float(price_min))
        if price_max not in (None, ""):
            domain &= Domain("list_price", "<=", float(price_max))
        if sample_type:
            domain &= Domain("parameter_id.sample_type_ids", "child_of", sample_type.id) | Domain(
                "service_package_id.sample_type_ids", "child_of", sample_type.id
            )
        if group:
            domain &= Domain("parameter_id.group_ids", "child_of", group.id) | Domain(
                "service_package_id.line_ids.parameter_id.group_ids", "child_of", group.id
            )
        return domain

    def _catalog_offer(self):
        """What the catalog shows of the product: its name and today's price, the day the price next changes and the
        price from then, and for a package its parameters and its regulation; for a parameter its sample types. A customer sees only the
        parameters of a package they can order, priced as their sum, and the sample types they can order it on."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        package = self.service_package_id
        lines = package.line_ids
        if package and self.env.user.share:
            sold = self._sold_parameters()
            lines = lines.filtered(lambda line: line.parameter_id in sold)
        prices = (package.line_ids.parameter_id if package else self.parameter_id).price_ids
        upcoming = prices.period_ids.filtered(
            lambda period: bool(period.valid_from and period.valid_from > today)
        ).sorted("valid_from")[:1]
        priced = package or self.parameter_id.price_ids[:1]
        if upcoming and not priced._is_priced_on(upcoming.valid_from):
            upcoming = upcoming.browse()
        price = priced.list_price
        if lines != package.line_ids:
            price = sum(line.parameter_id.price_ids[:1].list_price * line.quantity for line in lines)
            upcoming = upcoming.browse()
        if self.env.user.share or package:
            sample_types = self._orderable_sample_types()
        else:
            sample_types = self.parameter_id.sample_type_ids
        return {
            "name": (package or self.parameter_id).name,
            "price": price,
            "next_date": upcoming.valid_from,
            "next_price": priced._price_on(upcoming.valid_from) if upcoming else 0,
            "lines": lines,
            "regulation": package.regulation_id.code,
            "sample_types": ", ".join(name or "" for name in sample_types.mapped("name")),
        }

    @api.model
    def catalog_filters(self):
        return {
            "sample_types": self.env[MODEL_SAMPLE_TYPE].sudo().search(Domain.TRUE),
            "groups": self.env[MODEL_PARAMETER_GROUP].sudo().search(Domain.TRUE),
        }
