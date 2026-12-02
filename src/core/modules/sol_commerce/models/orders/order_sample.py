from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_list

from odoo.addons.sol_commerce.constants.models import MODEL_ORDER_SAMPLE, MODEL_SALE_ORDER, MODEL_SALE_ORDER_LINE
from odoo.addons.sol_commerce.constants.orders import FROZEN_SAMPLE_FIELDS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_REGULATION,
    MODEL_SAMPLE_TYPE,
)
from odoo.addons.sol_laboratory.fields.written_text import WrittenChar
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_order_sample as OrderSampleBase
else:
    OrderSampleBase = object


# Mẫu Đơn Hàng
class OrderSample(models.Model, OrderSampleBase):
    _name = MODEL_ORDER_SAMPLE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Order Sample"
    _order = "order_id, sequence, id"
    _rec_name = "customer_sample_name"
    _permission_actions = ("read", "create", "edit", "delete")

    if not TYPE_CHECKING:
        # The order.
        order_id = fields.Many2one(MODEL_SALE_ORDER, required=True, ondelete="cascade", index=True)
        # Name the customer gives the sample, such as "Lavie bottled water 1 L", or its sample type's name in each
        # language when the customer gave none.
        customer_sample_name = WrittenChar(string="Customer's Sample Name", required=True, translate=True)
        # The sample type (nền mẫu), such as bottled drinking water.
        sample_type_id = fields.Many2one(MODEL_SAMPLE_TYPE, required=True, ondelete="restrict")
        # Whether the sample is solid, liquid, gas or semi-solid; empty for a sample created when the quotation is sent
        # until its handover.
        physical_state = fields.Selection(
            [("solid", "Solid"), ("liquid", "Liquid"), ("gas", "Gas"), ("semi_solid", "Semi-solid")]
        )
        # The regulation the sample's results are compared with; empty when none.
        regulation_id = fields.Many2one(MODEL_REGULATION, ondelete="restrict")
        # Why the sample keeps a regulation that is no longer in force; empty while it is.
        regulation_notice = fields.Char(compute="_compute_regulation_notice")
        # Position of the sample in the order.
        sequence = fields.Integer(default=10)
        # Lines whose first sample this is; a line ordered in a quantity is also tested on the next samples of its
        # sample type.
        line_ids = fields.One2many(MODEL_SALE_ORDER_LINE, "sample_id", string="Lines")
        # The parameters and packages tested on the sample, as Sales reads them when naming it.
        tested_summary = fields.Char(string="Tested on It", compute="_compute_tested_summary")

    @api.depends("regulation_id.valid_until")
    def _compute_regulation_notice(self):
        for sample in self:
            sample.regulation_notice = sample.regulation_id._expiry_notice() if sample.regulation_id else False

    @api.depends(
        "sequence",
        "sample_type_id",
        "order_id.sample_ids.sequence",
        "order_id.order_line.product_uom_qty",
        "order_id.order_line.sample_type_id",
        "order_id.order_line.product_id",
    )
    def _compute_tested_summary(self):
        for sample in self:
            names = sample._tested_lines().mapped("product_id.display_name")
            sample.tested_summary = format_list(self.env, names) if names else False

    def _position(self):
        """Which of the order's samples of its sample type the sample is, from 1."""
        self.ensure_one()
        # A form edits a copy of the sample; its place is the one of the stored sample.
        sample = self._origin or self
        same = sample.order_id.sample_ids.filtered(lambda item: item.sample_type_id == sample.sample_type_id)
        ordered = same.sorted(lambda item: (item.sequence, item.id)).ids
        return ordered.index(sample.id) + 1 if sample.id in ordered else len(ordered) + 1

    def _tested_lines(self):
        """The catalog lines tested on the sample: a line ordered in a quantity of k is tested on the first k samples of
        its sample type."""
        self.ensure_one()
        sample = self._origin or self
        position = self._position()
        return sample.order_id._catalog_lines().filtered(
            lambda line: line.sample_type_id == sample.sample_type_id and int(line.product_uom_qty) >= position
        )

    @api.model_create_multi
    def create(self, vals_list):
        orders = self.env[MODEL_SALE_ORDER].browse([vals["order_id"] for vals in vals_list if vals.get("order_id")])
        orders._check_content_freeze()
        samples = super().create(vals_list)
        samples._check_regulation()
        return samples

    def write(self, vals):
        if FROZEN_SAMPLE_FIELDS & set(vals):
            self.order_id._check_content_freeze()
        result = super().write(vals)
        if "sample_type_id" in vals:
            for sample in self:
                sample._tested_lines()._check_offered_on_sample()
        if {"regulation_id", "sample_type_id"} & set(vals):
            self._check_regulation()
        return result

    def _check_regulation(self):
        # A regulation chosen for a sample, or a sample type chosen for a sample with one, is a new selection.
        for sample in self.filtered("regulation_id"):
            sample.regulation_id._check_selectable(sample.sample_type_id)

    def unlink(self):
        self.order_id._check_content_freeze()
        return super().unlink()

    def _test_request_values(self):
        """The sample as a test request takes it: a package carries its parameters, any other line is one parameter,
        each with its accepted way of testing, and the sampling kept with the accepted quotation."""
        self.ensure_one()
        lines = []
        for line in self._tested_lines():
            if line.product_id.product_tmpl_id.service_package_id:
                lines.append({"parameters": [part._test_values() for part in line.linked_line_ids]})
            else:
                lines.append(line._test_values())
        return {
            "customer_sample_name": in_every_language(
                self.env, lambda lang: self.with_context(lang=lang).customer_sample_name or ""
            ),
            "sample_type_id": self.sample_type_id.id,
            "physical_state": self.physical_state,
            "regulation_id": self.regulation_id.id,
            "lines": lines,
            "sampling": self.order_id._latest_quotation().sampling_ids.filtered(
                lambda row: row.order_sample_id == self
            ),
        }
