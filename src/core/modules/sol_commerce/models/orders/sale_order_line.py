from typing import TYPE_CHECKING, cast

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ORDER_SAMPLE,
    MODEL_PRODUCT_TEMPLATE,
    MODEL_SALE_ORDER,
    MODEL_SALE_ORDER_LINE,
)
from odoo.addons.sol_commerce.constants.orders import FROZEN_LINE_FIELDS, PORTAL_LOCKED_LINE_FIELDS
from odoo.addons.sol_laboratory.constants.catalog import WAY_BY_METHOD
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
    MODEL_SAMPLING_REQUIREMENT,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order_line as SaleOrderLineBase
else:
    SaleOrderLineBase = object


def _sampling_summary(rows, count=1):
    """How many containers of each sampling row, with its amount, one row a line, and the distinct preservations; each
    False when there is none."""
    volumes = []
    preservations = []
    for row in rows:
        amount = f"{row['amount']:g} {row['unit'].name}" if row.get("unit") else f"{row['amount']:g}"
        container = row["requirements"][:1].container_type
        volumes.append(f"{count} × {amount} ({container})" if container else f"{count} × {amount}")
        preservation = row["requirements"][:1].preservation
        if preservation and preservation not in preservations:
            preservations.append(preservation)
    return "\n".join(volumes) or False, ", ".join(preservations) or False


# Dòng Đơn Hàng
class SaleOrderLine(models.Model, SaleOrderLineBase):
    _name = MODEL_SALE_ORDER_LINE
    _inherit = [MODEL_AUDIT_MIXIN, MODEL_SALE_ORDER_LINE]

    if not TYPE_CHECKING:
        # The sample the line is tested on.
        sample_id = fields.Many2one(MODEL_ORDER_SAMPLE, ondelete="restrict", index="btree_not_null", copy=False)
        # Expected physical sample count calculated from sampling requirements and order quantity.
        expected_sample_count = fields.Integer(string="Sample Quantity", compute="_compute_expected_sample_summary")
        # Concise sample volume and container summary shown inline on the order line.
        expected_sample_summary = fields.Char(string="Sample Volume", compute="_compute_expected_sample_summary")
        # Sample preservation condition shown when opening the order line form.
        sampling_preservation = fields.Char(string="Preservation", compute="_compute_expected_sample_summary")
        # Standard turnaround in working days of the line's chosen way(s) of testing.
        turnaround_days = fields.Integer(string="Turnaround (working days)", compute="_compute_line_turnaround_days")
        # The sample type the line is tested on: chosen, or the type of its sample; a package's parameter takes its
        # package's.
        sample_type_id = fields.Many2one(
            MODEL_SAMPLE_TYPE,
            compute="_compute_sample_type_id",
            recursive=True,
            store=True,
            readonly=False,
            ondelete="restrict",
            index="btree_not_null",
            domain="[('id', 'in', offered_sample_type_ids)]",
        )
        # The sample types every parameter of the line can be ordered on.
        offered_sample_type_ids = fields.Many2many(
            MODEL_SAMPLE_TYPE, string="Offered Sample Types", compute="_compute_offered_sample_type_ids"
        )
        # The way of testing the line's parameter is tested by: chosen, or the parameter's default on the sample type
        # when it is available. Empty on a package line, whose parameters each carry their own.
        parameter_method_id = fields.Many2one(
            MODEL_PARAMETER_METHOD,
            string="Way of Testing",
            compute="_compute_parameter_method_id",
            store=True,
            readonly=False,
            ondelete="restrict",
            domain="[('id', 'in', offered_method_ids)]",
        )
        # The ways of testing that can be chosen for the line's parameter on its sample type, one per method.
        offered_method_ids = fields.Many2many(
            MODEL_PARAMETER_METHOD, string="Offered Ways of Testing", compute="_compute_offered_method_ids"
        )
        # Why the default way of testing of the line's parameters on the sample's type is unavailable, and the ways to
        # choose instead; empty when every default is available.
        default_way_notice = fields.Char(string="Default Way", compute="_compute_default_way_notice")

    def _is_package_part(self):
        return bool(self.linked_line_id or self.linked_virtual_id)

    def _get_sale_order_line_multiline_description_sale(self):
        # A package's parameter is part of the package, not an option for it, and shows under it; it keeps only its
        # own description, so each reader reads the parameter's name in their language.
        if not self._is_package_part():
            return super()._get_sale_order_line_multiline_description_sale()
        parts: list[str] = [self._get_sale_order_line_multiline_description_variants() or ""]
        if self.product_id.description_sale:
            parts.insert(0, str(self.product_id.get_product_multiline_description_sale(with_display_name=False)))
        return "\n".join(part for part in parts if part)

    def _is_catalog_line(self):
        template = self.product_id.product_tmpl_id or self.product_template_id
        return bool(template.parameter_id or template.service_package_id)

    def _catalog_lines(self):
        """The parameters and packages the customer ordered; the parameters inside a package are not among them."""
        return self.filtered(
            lambda line: not line.display_type and not line._is_package_part() and line._is_catalog_line()
        )

    def _frozen_lines(self):
        """Lines whose price, discount and taxes no longer follow the catalog.

        These are the lines of an order a quotation was sent for, and the parameters inside a package, which cost 0.
        """
        saved = self.filtered(lambda line: isinstance(line.id, int))
        quoted = saved.order_id.sudo().filtered("quotation_ids")
        return self.filtered(lambda line: line._is_package_part() or (line in saved and line.order_id in quoted))

    def _compute_price_unit(self):
        return super(SaleOrderLine, self - self._frozen_lines())._compute_price_unit()

    def _compute_discount(self):
        return super(SaleOrderLine, self - self._frozen_lines())._compute_discount()

    @api.constrains("product_uom_qty", "product_id", "display_type")
    def _check_catalog_quantity(self):
        for line in self._catalog_lines():
            if line.product_uom_qty < 1:
                raise ValidationError(self.env._("A catalog line needs a quantity of at least 1."))

    @api.constrains("sample_id", "order_id")
    def _check_sample_order(self):
        for line in self.filtered("sample_id"):
            if line.sample_id.order_id != line.order_id:
                raise ValidationError(self.env._("A line can only be tested on a sample of its own order."))

    @api.constrains("sample_id", "sample_type_id")
    def _check_sample_type_of_sample(self):
        for line in self.filtered("sample_id"):
            if line.sample_type_id != line.sample_id.sample_type_id:
                raise ValidationError(
                    self.env._(
                        "%(item)s is tested on %(sample)s, so its sample type is %(sample_type)s.",
                        item=line.product_id.display_name,
                        sample=line.sample_id.display_name,
                        sample_type=line.sample_id.sample_type_id.display_name,
                    )
                )

    @api.depends(
        "product_id",
        "product_template_id",
        "product_uom_qty",
        "sample_type_id",
        "parameter_method_id",
        "parameter_method_id.method_id",
        "linked_line_ids.parameter_method_id",
        "linked_line_ids.parameter_method_id.method_id",
    )
    def _compute_expected_sample_summary(self):
        requirements = self.env[MODEL_SAMPLING_REQUIREMENT].sudo()
        for line in self:
            if line._is_package_part():
                line.expected_sample_count = 0
                line.expected_sample_summary = False
                line.sampling_preservation = False
                continue
            ways = (line._package_parts() | line)._resolved_ways()
            methods = self.env[MODEL_PARAMETER_METHOD].concat(ways).sudo().method_id
            if not line.sample_type_id or not methods:
                line.expected_sample_count = 0
                line.expected_sample_summary = False
                line.sampling_preservation = False
                continue
            rows, _missing = requirements._sampling_rows(line.sample_type_id, methods)
            groups = {row["group"] for row in rows}
            count = max(int(line.product_uom_qty), 1)
            line.expected_sample_count = count * len(groups) if groups else 0
            line.expected_sample_summary, line.sampling_preservation = _sampling_summary(rows, count)

    @api.depends(
        "product_id",
        "product_template_id",
        "sample_type_id",
        "parameter_method_id",
        "parameter_method_id.turnaround_days",
        "linked_line_ids.parameter_method_id",
        "linked_line_ids.parameter_method_id.turnaround_days",
    )
    def _compute_line_turnaround_days(self):
        for line in self:
            if line.display_type or line.is_downpayment:
                line.turnaround_days = 0
                continue
            ways = (line._package_parts() | line)._resolved_ways() if line._package_of() else line._resolved_ways()
            line.turnaround_days = max((way.sudo().turnaround_days for way in ways), default=0)

    @api.onchange("product_template_id")
    def _onchange_product_template_id(self):
        super()._onchange_product_template_id()
        if self.product_template_id and self.product_id.product_tmpl_id != self.product_template_id:
            self.product_id = self.product_template_id.product_variant_id

    @api.onchange("product_template_id", "product_id")
    def _onchange_product_sample_type(self):
        if self._is_package_part() or self.sample_id or not self._parameters():
            return
        choices = self._sample_type_choices()
        if self.sample_type_id in choices:
            return
        if len(choices) == 1:
            self.sample_type_id = choices
            return
        existing = (self.order_id.product_line_ids - self)._catalog_lines().sample_type_id
        self.sample_type_id = existing if len(existing) == 1 and existing in choices else False

    @api.onchange("sample_type_id")
    def _onchange_sample_type_detach_sample(self):
        if self.sample_id and self.sample_id.sample_type_id != self.sample_type_id:
            self.sample_id = False

    @api.depends("product_id", "product_template_id", "order_id.partner_id")
    def _compute_offered_sample_type_ids(self):
        # A line without a parameter or package yet offers every sample type something on sale can be ordered on, so
        # the sample type can be chosen first.
        catalog = None
        for line in self:
            if line._parameters():
                line.offered_sample_type_ids = line._sample_type_choices()
                continue
            if catalog is None:
                catalog = self.env[MODEL_PRODUCT_TEMPLATE]._orderable_sample_types_of_catalog()
            line.offered_sample_type_ids = catalog

    @api.depends("sample_id.sample_type_id", "linked_line_id.sample_type_id")
    def _compute_sample_type_id(self):
        for line in self:
            line.sample_type_id = (
                line.sample_id.sample_type_id or line.linked_line_id.sample_type_id or line.sample_type_id
            )

    @api.depends("product_id", "sample_type_id", "order_id.partner_id")
    def _compute_offered_method_ids(self):
        for line in self:
            line.offered_method_ids = line._offered_ways()

    def _offered_ways(self):
        """The ways of testing the line's parameter can be chosen from on its sample type; none without both. A way the
        customer's own company tests as a subcontractor is never offered."""
        self.ensure_one()
        parameter = self._own_parameter()
        if not parameter or not self.sample_type_id:
            return self.env[MODEL_PARAMETER_METHOD]
        return parameter._offered_ways(self.sample_type_id, self.order_id.partner_id)

    @api.depends("product_id", "sample_type_id", "order_id.partner_id")
    def _compute_parameter_method_id(self):
        # A chosen way stays while it is still offered; otherwise only an available default is filled in, since
        # another way is never chosen silently.
        for line in self:
            parameter = line._own_parameter()
            if not parameter or not line.sample_type_id:
                line.parameter_method_id = False
                continue
            offered = line._offered_ways()
            if line.parameter_method_id not in offered:
                default = parameter._default_way(line.sample_type_id)
                line.parameter_method_id = default & offered

    @api.depends("product_id", "sample_type_id")
    def _compute_default_way_notice(self):
        for line in self:
            sample_type = line.sample_type_id
            notices = (
                [
                    parameter.with_context(**{WAY_BY_METHOD: True})._default_way_notice(sample_type)
                    for parameter in line._parameters()
                ]
                if sample_type
                else []
            )
            line.default_way_notice = " ".join(notice for notice in notices if isinstance(notice, str)) or False

    def _check_offered_on_sample(self, check_ways=True):
        """Refuse a parameter its sample type cannot be ordered on, or a way of testing that cannot be chosen there. It
        is checked when the line is ordered, not when a stored field is recomputed, since availability changes after an
        order is placed."""
        for line in self._catalog_lines().filtered("sample_type_id"):
            sample_type = line.sample_type_id
            refusals = [
                parameter.with_context(**{WAY_BY_METHOD: True})._order_refusal(sample_type)
                for parameter in line._parameters()
            ]
            refusals = [refusal for refusal in refusals if isinstance(refusal, str) and refusal]
            if check_ways:
                way = line.parameter_method_id.sudo().with_context(**{WAY_BY_METHOD: True})
                blocked = way and way._blocked_reason(sample_type)
                if blocked and not refusals:
                    refusals.append(
                        self.env._(
                            "%(way)s cannot be chosen on %(sample_type)s: %(reason)s",
                            way=way.display_name,
                            sample_type=sample_type.display_name,
                            reason=blocked,
                        )
                    )
            if refusals:
                raise ValidationError(" ".join(refusals))

    @api.constrains("parameter_method_id", "sample_type_id", "product_id")
    def _check_way_applies(self):
        for line in self.filtered("parameter_method_id"):
            way = line.parameter_method_id.sudo()
            if way.parameter_id != line._own_parameter() or not way._applicability(line.sample_type_id):
                raise ValidationError(
                    self.env._(
                        "%(way)s does not test %(item)s on %(sample_type)s.",
                        way=way.display_name,
                        item=line.product_id.display_name,
                        sample_type=line.sample_type_id.display_name or self.env._("no sample type"),
                    )
                )

    def _template(self):
        self.ensure_one()
        return (self.product_id.product_tmpl_id or self.product_template_id).sudo()

    def _parameters(self):
        # The parameter of a parameter line, or the parameters a package includes; read from the shared catalog.
        return self._template()._sold_parameters()

    def _own_parameter(self):
        # The parameter a parameter line or a package's parameter tests; empty on a package line.
        return self._template().parameter_id

    def _package_parts(self):
        """The parameter lines linked to this package line, whether saved or still in memory."""
        self.ensure_one()
        if self.linked_line_ids:
            return self.linked_line_ids
        pool = self.order_id.product_line_ids | self.order_id.order_line
        return pool._get_linked_lines_by_line().get(self, self.browse())

    def _sample_type_choices(self):
        """The sample types every parameter of the line can be ordered on."""
        self.ensure_one()
        return self._template()._orderable_sample_types(self.order_id.partner_id)

    def _preselect_sample_type(self):
        """Fill in the sample type of a line new in the cart when it can be ordered on only one; otherwise Sales
        chooses it before sending the quotation."""
        self.ensure_one()
        choices = self._sample_type_choices()
        if not self.sample_type_id and len(choices) == 1:
            self.sudo().sample_type_id = choices

    def _repeat(self, original):
        """Give a reordered line the sample type and, for a package, the parameters of the line it repeats, as far as
        they can still be ordered; a sample type that cannot is filled in only when one applies. A parameter the
        repeated line held outside its package becomes a line of its own on the same sample type. Returns the names of
        the parameters that could not be ordered again."""
        self.ensure_one()
        line = self.sudo()
        original = original.sudo()
        if original.sample_type_id and original.sample_type_id in line._sample_type_choices():
            line.sample_type_id = original.sample_type_id
        else:
            line._preselect_sample_type()
        omitted = []
        if original.linked_line_ids and line._package_of():
            held = original.linked_line_ids.product_id.product_tmpl_id
            products = held.filtered("sale_ok")
            omitted += (held - products).mapped("display_name")
            own = line._package_of().line_ids.parameter_id
            kept = products.parameter_id & own
            order, quantity = line.order_id, line.product_uom_qty
            if kept:
                line._set_package_parameters(kept)
            else:
                line.unlink()
            for product in products.filtered(lambda product: product.parameter_id not in own):
                if not order._add_detached_parameter(product, quantity, original.sample_type_id):
                    omitted.append(product.display_name)
        return omitted

    def _detach_outside_parameters(self):
        """Give each parameter the package line holds outside its package a line of its own on the line's sample
        type, as a package holds only its own parameters. Nothing changes when one of them can no longer be ordered
        on that sample type, or is tested more than once per package, which a line of its own cannot keep, so a
        parameter is never dropped, moved to another sample type or tested fewer times silently."""
        self.ensure_one()
        package = self._package_of()
        outside = self.linked_line_ids.filtered(
            lambda part: part.product_id.product_tmpl_id.sudo().parameter_id not in package.line_ids.parameter_id
        )
        partner = self.order_id.partner_id
        blocked = outside.filtered(
            lambda part: (
                part.product_uom_qty > self.product_uom_qty
                or not part.product_id.product_tmpl_id.sudo().sale_ok
                or not part.product_id.product_tmpl_id.sudo()._customer_can_order()
                or self.sample_type_id not in part.product_id.product_tmpl_id.sudo()._orderable_sample_types(partner)
            )
        ).product_id.product_tmpl_id
        if blocked:
            raise UserError(
                self.env._(
                    "%(package)s holds parameters that can no longer be ordered with it: %(parameters)s. Remove the "
                    "package from the cart and add it again.",
                    package=self.product_id.display_name,
                    parameters=", ".join(name or "" for name in blocked.mapped("display_name")),
                )
            )
        for part in outside:
            self.order_id._add_detached_parameter(
                part.product_id.product_tmpl_id, self.product_uom_qty, self.sample_type_id
            )

    def _check_ways_can_be_sent(self):
        """Refuse sending while a parameter has no way of testing or its way can no longer be offered."""
        missing = self.filtered(lambda line: not line.parameter_method_id)
        if missing:
            raise UserError(
                self.env._(
                    "Choose a way of testing for these items before sending the quotation:\n%s",
                    "\n".join(missing._way_label()),
                )
            )
        unavailable = self.filtered(lambda line: line.parameter_method_id not in line._offered_ways())
        if unavailable:
            raise UserError(
                self.env._(
                    "These ways of testing can no longer be offered; choose another before sending the quotation:\n%s",
                    "\n".join(
                        f"{label}: {line.parameter_method_id.display_name}. "
                        f"{line.parameter_method_id.sudo()._blocked_reason(line.sample_type_id) or ''}".strip()
                        for line, label in zip(unavailable, unavailable._way_label(), strict=True)
                    ),
                )
            )

    def _way_label(self):
        # Each line's parameter, after its package when it is a package's parameter.
        return [
            " – ".join(
                name for name in (line.linked_line_id.product_id.display_name, line.product_id.display_name) if name
            )
            for line in self
        ]

    def _test_values(self):
        # The parameter as a sample test takes it.
        self.ensure_one()
        return {
            "parameter_id": self._own_parameter().id,
            "quantity": self._tests_on_one_sample(),
            "parameter_method_id": self.parameter_method_id.id,
        }

    def _tests_on_one_sample(self):
        """How many times the line's parameter is tested on one sample: once, or as often as its package includes it.
        The ordered quantity gives the samples it is tested on."""
        self.ensure_one()
        package_line = self.linked_line_id
        if not package_line:
            return 1
        return max(int(self.product_uom_qty / (package_line.product_uom_qty or 1)), 1)

    def _way_lines(self):
        """The lines that are tested by a way of testing: parameter lines and the parameters inside a package."""
        return self.filtered(
            lambda line: not line.display_type and not line.is_downpayment and bool(line._own_parameter())
        )

    def _resolved_ways(self):
        """Ways of testing across parameter lines and not-yet-expanded package lines while editing."""
        ways = []
        for line in self:
            if line.display_type or line.is_downpayment:
                continue
            if line._own_parameter():
                way = line.parameter_method_id or line._offered_default_way()
                if way:
                    ways.append(way)
                continue
            ways += line._package_default_ways()
        return ways

    def _offered_default_way(self):
        """The parameter's default way on the line's sample type while it can be ordered; a line whose way was not
        offered when it got its sample type has none chosen."""
        self.ensure_one()
        parameter = self._own_parameter()
        if not parameter or not self.sample_type_id:
            return self.env[MODEL_PARAMETER_METHOD]
        return parameter._default_way(self.sample_type_id) & self._offered_ways()

    def _package_default_ways(self):
        """The default ways of testing, when offered on the line's sample type, of the parameters of a package line that
        is not expanded yet."""
        self.ensure_one()
        package = self._package_of()
        if not package or self._package_parts() or not self.sample_type_id:
            return []
        partner = self.order_id.partner_id
        ways = []
        for parameter in package.line_ids.parameter_id:
            way = parameter._default_way(self.sample_type_id) & parameter._offered_ways(self.sample_type_id, partner)
            if way:
                ways.append(way)
        return ways

    def _content_lines(self):
        # The lines of a down payment are Odoo's own bookkeeping and follow the invoice, confirmed or not.
        return self.filtered(lambda line: not line.is_downpayment)

    @api.model_create_multi
    def create(self, vals_list):
        order_ids = [vals["order_id"] for vals in vals_list if vals.get("order_id") and not vals.get("is_downpayment")]
        self.env[MODEL_SALE_ORDER].browse(order_ids)._check_content_freeze()
        # A package's parameter lines expanded on the order form are created after their package and linked to it on
        # creation, since Sales may not be allowed to write lines of an order they are only creating.
        parents = [vals for vals in vals_list if not vals.get("linked_virtual_id")]
        lines = super().create(parents) if parents else self.browse()
        by_virtual = {line.virtual_id: line.id for line in lines if line.virtual_id}
        parts = []
        for vals in vals_list:
            if vals.get("linked_virtual_id"):
                linked = by_virtual.get(vals["linked_virtual_id"])
                parts.append({**vals, "linked_line_id": linked} if linked else vals)
        if parts:
            lines |= super().create(parts)
            # The packages read their parameter lines while being created, before these existed.
            lines.invalidate_recordset(["linked_line_ids"])
        lines._add_package_parts()
        lines._check_offered_on_sample()
        return lines

    def unlink(self):
        self._content_lines().order_id._check_content_freeze()
        if not self.env.context.get("_replacing_package_parts"):
            orphaned = self.filtered(
                lambda line: bool(
                    line.linked_line_id
                    and line.linked_line_id not in self
                    and line.linked_line_id.exists()
                    and line.linked_line_id._package_of()
                )
            )
            if orphaned:
                raise UserError(
                    self.env._(
                        "A service package is ordered as a whole; remove the package instead of one of its parameters."
                    )
                )
        return super(SaleOrderLine, self | self.linked_line_ids).unlink()

    def write(self, vals):
        if set(vals) == {"linked_line_id"}:
            # Odoo links every new line to its package again after creating it; a link that is already set is not a
            # change, so it needs no write access to the order.
            changed = self.filtered(lambda line: line.linked_line_id.id != vals["linked_line_id"])
            if changed != self:
                return changed.write(vals) if changed else True
        if PORTAL_LOCKED_LINE_FIELDS & set(vals) and self.env.user.share and not self.env.su:
            raise AccessError(self.env._("You cannot change the price of an order."))
        self._check_write_content_freeze(vals)
        replaced = (
            self.filtered(lambda line: bool(line.linked_line_ids and line.product_id.id != vals["product_id"]))
            if "product_id" in vals
            else self.browse()
        )
        if "sample_type_id" in vals and "sample_id" not in vals:
            mismatched = self.filtered(
                lambda line: bool(line.sample_id and line.sample_id.sample_type_id.id != vals["sample_type_id"])
            )
            if mismatched:
                super(SaleOrderLine, cast("SaleOrderLine", mismatched)).write({"sample_id": False})
                if mismatched.linked_line_ids:
                    super(SaleOrderLine, cast("SaleOrderLine", mismatched.linked_line_ids)).write({"sample_id": False})
        result = super().write(vals)
        if replaced:
            replaced.with_context(_replacing_package_parts=True).linked_line_ids.unlink()
            replaced._add_package_parts()
        if "product_uom_qty" in vals:
            self._sync_package_part_quantities()
        parts = self.linked_line_ids if "sample_id" in vals else self.browse()
        if parts:
            parts.write({"sample_id": vals["sample_id"]})
        if {"product_id", "sample_type_id", "sample_id", "linked_line_id", "parameter_method_id"} & set(vals):
            self._check_offered_on_sample()
        return result

    def _check_write_content_freeze(self, vals):
        """Refuse writing vals when it changes the content of an order that is frozen."""
        if FROZEN_LINE_FIELDS & set(vals):
            # A down payment that would become content counts as content too.
            lines = self if "is_downpayment" in vals else self._content_lines()
            lines.order_id._check_content_freeze()
        if vals.get("order_id") and self._content_lines():
            # A line moved onto another order changes that order's content too.
            self.env[MODEL_SALE_ORDER].browse(vals["order_id"])._check_content_freeze()

    def _package_of(self):
        return self._template().service_package_id.sudo()

    def _add_package_parts(self):
        """Give every package line one zero-priced line for each parameter the package includes."""
        parts = []
        for line in self._catalog_lines():
            package = line._package_of()
            # Sales may not yet be allowed to read the lines of an order they are creating.
            if package and not line.sudo().linked_line_ids:
                parts += line._package_part_vals({item.parameter_id: item.quantity for item in package.line_ids})
        if parts:
            self.create(parts)
            for order in self.order_id:
                order.sudo()._align_package_part_sequences()

    def _package_part_variants(self, quantities):
        """The product variant of each parameter, with the number of times it is tested per package."""
        products = (
            self.env[MODEL_PRODUCT_TEMPLATE]
            .sudo()
            .with_context(active_test=False)
            .search([("parameter_id", "in", [parameter.id for parameter in quantities])])
        )
        variants = {product.parameter_id: product.product_variant_ids[:1] for product in products}
        chosen = []
        for parameter, quantity in quantities.items():
            variant = variants.get(parameter)
            if not variant:
                raise UserError(
                    self.env._("%s has no price, so the package cannot be ordered.", parameter.display_name)
                )
            chosen.append((quantity, variant))
        return chosen

    def _package_part_vals(self, quantities):
        """Values of the zero-priced lines of a package line for the parameters, each tested the given number of times
        per package."""
        self.ensure_one()
        return [
            {
                "order_id": self.order_id.id,
                "product_id": variant.id,
                "product_uom_qty": quantity * self.product_uom_qty,
                "linked_line_id": self.id,
                "sample_id": self.sample_id.id,
                "sample_type_id": self.sample_type_id.id,
                "sequence": self.sequence,
                "price_unit": 0.0,
                "tax_ids": [Command.clear()],
            }
            for quantity, variant in self._package_part_variants(quantities)
        ]

    def _onchange_package_part_vals(self, package):
        """Values for the in-memory parameter lines expanded when a package is selected on the order form."""
        self.ensure_one()
        quantities = {item.parameter_id: item.quantity for item in package.line_ids}
        return [
            {
                "product_id": variant.id,
                "product_template_id": variant.product_tmpl_id.id,
                "product_uom_qty": quantity * self.product_uom_qty,
                "linked_line_id": self._origin.id if self._origin else False,
                "linked_virtual_id": self.virtual_id if not self._origin else False,
                "sample_type_id": self.sample_type_id.id,
                "sequence": self.sequence,
                "price_unit": 0.0,
                "tax_ids": [Command.clear()],
            }
            for quantity, variant in self._package_part_variants(quantities)
        ]

    def _sync_package_part_quantities(self):
        for line in self._catalog_lines():
            per_package = line._package_parameters() or {}
            for part in line.linked_line_ids:
                parameter = part.product_id.product_tmpl_id.sudo().parameter_id
                part.product_uom_qty = per_package.get(parameter, 1) * line.product_uom_qty
