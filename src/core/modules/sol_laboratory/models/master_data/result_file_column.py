from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_MEASUREMENT_UNIT,
    MODEL_PERMISSION_MIXIN,
    MODEL_RESULT_FILE_COLUMN,
    MODEL_RESULT_FILE_FORMAT,
    MODEL_TEST_PARAMETER,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_result_file_column as ResultFileColumnBase
else:
    ResultFileColumnBase = object


# Cột Tệp Kết Quả
class ResultFileColumn(models.Model, ResultFileColumnBase):
    _name = MODEL_RESULT_FILE_COLUMN
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Result File Column"
    _order = "format_id, id"
    _permission_actions = ("create", "edit", "delete")

    if not TYPE_CHECKING:
        # The format the column belongs to.
        format_id = fields.Many2one(MODEL_RESULT_FILE_FORMAT, string="Format", required=True, ondelete="cascade")
        # The parameter whose measured value the column holds.
        parameter_id = fields.Many2one(MODEL_TEST_PARAMETER, required=True, ondelete="restrict", index=True)
        # Header of the column, compared without diacritics, letter case or punctuation, such as nong_do_ppb.
        column = fields.Char(required=True)
        # The unit of the values in the column; empty when they are in the unit of the result.
        unit_id = fields.Many2one(MODEL_MEASUREMENT_UNIT, string="Unit", ondelete="restrict")

    _format_parameter_unique = models.Constraint(
        "UNIQUE(format_id, parameter_id)", "A result file format has one column per parameter."
    )

    @api.depends("format_id", "parameter_id", "column")
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.format_id.name or ''} – {line.parameter_id.name or ''} ({line.column or ''})"
