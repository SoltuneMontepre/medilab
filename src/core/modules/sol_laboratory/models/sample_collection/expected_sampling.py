from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.tools.misc import get_lang

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_EXPECTED_SAMPLING,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE,
    MODEL_SAMPLING_SNAPSHOT_MIXIN,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_expected_sampling as ExpectedSamplingBase
else:
    ExpectedSamplingBase = object


# Nhu Cầu Lấy Mẫu Dự Kiến
class ExpectedSampling(models.Model, ExpectedSamplingBase):
    _name = MODEL_EXPECTED_SAMPLING
    _inherit = [MODEL_SAMPLING_SNAPSHOT_MIXIN, MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Expected Sampling"
    _order = "sample_id, group_number, id"
    _permission_actions = ("read",)

    if not TYPE_CHECKING:
        # The sample of the test request the sampling needs are expected for.
        sample_id = fields.Many2one(MODEL_SAMPLE, required=True, ondelete="cascade", index=True)

    def _groups(self):
        """The sampling groups, each with its container, amount and unit, as staff see them when they record what was
        handed over; the methods that state no requirement are left out."""
        return [
            {"container_type": row.container_type or "", "amount": row.amount, "unit": row.unit_id.name or ""}
            for row in self.filtered("group_number")
        ]

    def _describe(self):
        """The sampling groups on one line, such as "500 mL (1 L glass bottle), 1 kg"."""
        parts = []
        decimal_point = get_lang(self.env).decimal_point
        for group in self._groups():
            count = f"{group['amount']:g}".replace(".", decimal_point)
            amount = f"{count} {group['unit']}".strip() if group["amount"] else ""
            container = group["container_type"]
            parts.append(f"{amount} ({container})" if amount and container else amount or container)
        return ", ".join(part for part in parts if part)
