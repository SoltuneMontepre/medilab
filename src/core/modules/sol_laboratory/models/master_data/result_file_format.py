from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE,
    MODEL_PERMISSION_MIXIN,
    MODEL_RESULT_FILE_COLUMN,
    MODEL_RESULT_FILE_FORMAT,
)
from odoo.addons.sol_laboratory.constants.result_files import (
    COMMA,
    DECIMAL_COMMA,
    DECIMAL_POINT,
    SEMICOLON,
    TAB,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_result_file_format as ResultFileFormatBase
else:
    ResultFileFormatBase = object


# Định Dạng Tệp Kết Quả
class ResultFileFormat(models.Model, ResultFileFormatBase):
    _name = MODEL_RESULT_FILE_FORMAT
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_ARCHIVE_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Result File Format"
    _order = "name"
    _permission_actions = ("create", "edit", "archive", "delete")
    _audit_children = ("column_ids",)

    if not TYPE_CHECKING:
        # Name of the format, such as the instrument's export it reads.
        name = fields.Char(required=True)
        # The character between the columns of the file.
        delimiter = fields.Selection(
            [(COMMA, "Comma"), (SEMICOLON, "Semicolon"), (TAB, "Tab")], required=True, default=COMMA
        )
        # The character before the decimals of a number in the file.
        decimal_separator = fields.Selection(
            [(DECIMAL_POINT, "Point"), (DECIMAL_COMMA, "Comma")], required=True, default=DECIMAL_POINT
        )
        # Header of the column holding each row's lab code, compared without diacritics, letter case or punctuation.
        sample_column = fields.Char(string="Lab Code Column", required=True)
        # The column of each parameter the file holds.
        column_ids = fields.One2many(MODEL_RESULT_FILE_COLUMN, "format_id", string="Parameter Columns")
        # The machines whose files are in this format.
        machine_ids = fields.One2many(MODEL_MACHINE, "result_file_format_id", string="Machines")
        # False when the format is archived.
        active = fields.Boolean(default=True)

    _name_unique = models.Constraint("UNIQUE(name)", "A result file format with this name already exists.")
