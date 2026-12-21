from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_SAMPLING, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import QUOTATION_REPLACED
from odoo.addons.sol_commerce.constants.xml_ids import EXPECTED_SAMPLING_TEMPLATE
from odoo.addons.sol_commerce.services.expected_sampling import group_sampling_entries, sampling_entry
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLING_REQUIREMENT

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderSamplingBase
else:
    SaleOrderSamplingBase = object


# Đơn Hàng: the expected samples, containers and amounts of the order, from its methods' sampling requirements.
class SaleOrderSampling(models.Model, SaleOrderSamplingBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # The expected samples, containers and amounts shown to sales and the customer before sending.
        expected_sampling_html = fields.Html(
            string="Expected Samples", compute="_compute_expected_sampling_html", sanitize=False
        )

    @api.depends(
        "state",
        "quotation_ids.status",
        "order_line.product_uom_qty",
        "order_line.sample_id",
        "order_line.sample_type_id",
        "order_line.parameter_method_id",
    )
    def _grouped_expected_sampling(self):
        """The expected samples grouped for display so identical samples show with a count."""
        return group_sampling_entries(self._expected_sampling())

    def _compute_expected_sampling_html(self):
        for order in self:
            order.expected_sampling_html = self.env["ir.qweb"]._render(
                EXPECTED_SAMPLING_TEMPLATE, {"entries": order._grouped_expected_sampling()}
            )

    def _sampling_quotation(self):
        """The quotation whose kept sampling the order follows: the latest one sent, until a revision starts."""
        self.ensure_one()
        latest = self._latest_quotation()
        if latest and self.state != "draft" and latest.status != QUOTATION_REPLACED:
            return latest
        return latest.browse()

    def _sampling_inputs(self):
        """What the sampling of each sample is calculated from: the order sample, or a sample still to be created for
        lines the quotation has not given their samples yet, and the testing methods of the ways chosen for the lines
        tested on it, a package's parameters included.

        A sample type has as many samples as the largest quantity ordered on it, and a line ordered in a quantity of k
        is tested on the first k of them.
        """
        self.ensure_one()
        inputs = []
        lines = self.order_line._way_lines().filtered("sample_type_id")
        for sample_type in lines.sample_type_id:
            typed = lines.filtered(lambda line, sample_type=sample_type: line.sample_type_id == sample_type)
            quantities = {line: int((line.linked_line_id or line).product_uom_qty) for line in typed}
            samples = self.sample_ids.filtered(
                lambda item, sample_type=sample_type: item.sample_type_id == sample_type
            ).sorted(lambda item: (item.sequence, item.id))
            for position in range(1, max(quantities.values()) + 1):
                tested = typed.filtered(lambda line, position=position: quantities[line] >= position)
                inputs.append(
                    {
                        "sample": samples[position - 1 : position],
                        "sample_type": sample_type,
                        "methods": tested.parameter_method_id.sudo().method_id,
                    }
                )
        return inputs

    def _expected_sampling(self):
        """The expected samples of each sample of the order, as kept with its quotation or calculated now."""
        self.ensure_one()
        quotation = self._sampling_quotation()
        if quotation:
            return quotation.sampling_ids._sampling_entries()
        requirements = self.env[MODEL_SAMPLING_REQUIREMENT].sudo()
        entries = []
        for item in self._sampling_inputs():
            rows, missing = requirements._sampling_rows(item["sample_type"], item["methods"])
            groups = [
                {
                    "group": row["group"],
                    "container_type": row["requirements"][:1].container_type,
                    "preservation": row["requirements"][:1].preservation,
                    "amount": row["amount"],
                    "unit": row["unit"],
                    "methods": row["methods"],
                }
                for row in rows
            ]
            entries.append(sampling_entry(item["sample"], item["sample_type"], groups, missing))
        return entries

    def _keep_sampling(self, quotation):
        """Keep the order's sampling with the quotation sent, so later catalog changes do not rewrite it."""
        self.ensure_one()
        requirements = self.env[MODEL_SAMPLING_REQUIREMENT].sudo()
        snapshots = self.env[MODEL_QUOTATION_SAMPLING].sudo()
        for item in self._sampling_inputs():
            rows, missing = requirements._sampling_rows(item["sample_type"], item["methods"])
            snapshots._create_rows(
                {
                    "quotation_id": quotation.id,
                    "order_sample_id": item["sample"].id,
                    "sample_type_id": item["sample_type"].id,
                },
                rows,
                missing,
            )
