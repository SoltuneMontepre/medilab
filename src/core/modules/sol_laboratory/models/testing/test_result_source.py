import posixpath
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.laboratory_files import FILE_READ
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.result_files import (
    DELIMITERS,
    MAX_READ_SIZE,
    PHONE_SIGNING_CONTEXT,
    READ_SOURCE_CONTEXT,
    READABLE_EXTENSIONS,
)
from odoo.addons.sol_laboratory.constants.xml_ids import LABORATORY_FILES_GROUP
from odoo.addons.sol_laboratory.services import laboratory_bucket, result_file

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultBase
else:
    TestResultBase = object

# Decimals a value converted to the result's unit is rounded to, so a factor such as 0.001 adds no float noise.
CONVERTED_DIGITS = 12


# Kết Quả Thử Nghiệm: the value read from a file linked to the result, and the raw data its machine requires.
class TestResultSource(models.Model, TestResultBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # The linked file version the value was read from; empty when the tester typed the value.
        source_version_id = fields.Many2one(
            MODEL_LABORATORY_FILE_VERSION,
            string="Value Read From",
            ondelete="restrict",
            index="btree_not_null",
            readonly=True,
            copy=False,
            groups=LABORATORY_FILES_GROUP,
        )
        # The line of that file the value was read from, header first.
        source_line = fields.Integer(string="Read From Line", readonly=True, copy=False)
        # True when the file the value was read from was saved again after the version read.
        source_outdated = fields.Boolean(compute="_compute_source_outdated")
        # The format the machine's files are read in; empty when its values are typed.
        result_file_format_id = fields.Many2one(related="machine_id.result_file_format_id")

    @api.depends("source_version_id")
    def _compute_source_outdated(self):
        for result in self:
            version = result.sudo().source_version_id
            result.source_outdated = bool(version) and version != version.file_id.current_version_id

    def write(self, vals):
        written = super().write(vals)
        if not self.env.context.get(READ_SOURCE_CONTEXT) and {"value", "file_version_ids"} & set(vals):
            # A typed value, or unlinking the file the value was read from, forgets where the value came from.
            typed = "value" in vals
            self.sudo().filtered(
                lambda result: bool(
                    result.source_version_id and (typed or result.source_version_id not in result.file_version_ids)
                )
            ).write({"source_version_id": False, "source_line": False})
        return written

    def _check_signable(self):
        super()._check_signable()
        if (
            self.status == STATE_NONE
            and self.sudo().machine_id.raw_data_required
            and not self.sudo().file_version_ids
            and not self.env.context.get(PHONE_SIGNING_CONTEXT)
        ):
            raise UserError(
                self.env._(
                    "%s requires the raw data the result was measured into: link its file before sending the result.",
                    self.sudo().machine_id.display_name,
                )
            )

    def action_read_file_value(self, file_id):
        """Link the current version of a file of the sample's folders to the draft result, and put on the result the value
        it holds for its sample and parameter, in the result's unit, with the line it was read from."""
        self.ensure_one()
        if self.status != STATE_NONE:
            raise UserError(self.env._("Only a draft result reads its value from a file."))
        file = self.env[MODEL_LABORATORY_FILE].browse(file_id).exists()
        if not file:
            raise UserError(self.env._("This file no longer exists."))
        file._check_file_access(FILE_READ)
        version = file.sudo().current_version_id
        column = self._source_column()
        cell = self._source_cell(version, column)
        read = result_file.number(cell.text, column.format_id.decimal_separator)
        if read is None:
            raise UserError(
                self.env._(
                    'Line %(line)s holds "%(text)s", which is not a number: enter the result yourself.',
                    line=cell.line,
                    text=cell.text,
                )
            )
        value = self._read_in_result_unit(read[0], column.unit_id)
        if version not in self.sudo().file_version_ids:
            self._link_file_version(version)
        self.with_context(**{READ_SOURCE_CONTEXT: True}).write({"value": value})
        self.sudo().write({"source_version_id": version.id, "source_line": cell.line})

    def _source_column(self):
        """The column of the result's parameter in the format of its machine's files."""
        file_format = self.sudo().machine_id.result_file_format_id
        if not file_format:
            raise UserError(
                self.env._(
                    "The machine of %s has no result file format, so its value is entered by hand.", self.display_name
                )
            )
        column = file_format.column_ids.filtered(lambda line: line.parameter_id == self.parameter_id)[:1]
        if not column:
            raise UserError(
                self.env._(
                    "The result file format %(format)s has no column for %(parameter)s.",
                    format=file_format.name,
                    parameter=self.parameter_id.display_name,
                )
            )
        return column

    def _source_cell(self, version, column):
        """The one cell of the column on the row of the result's sample in the file version."""
        name = posixpath.basename(version.file_id.path or "")
        if posixpath.splitext(name)[1].lstrip(".").lower() not in READABLE_EXTENSIONS:
            raise UserError(self.env._("%s is not a CSV or text file, so its value is entered by hand.", name))
        if version.size > MAX_READ_SIZE:
            raise UserError(self.env._("%s is too large to read a value from: enter the result yourself.", name))
        if not version.content_id:
            raise UserError(self.env._("This version's content was removed after administrator approval."))
        try:
            data = version.content_id._read_bytes()
        except laboratory_bucket.BucketUnavailable as error:
            raise UserError(self.env._("The laboratory files cannot be reached now; try again later.")) from error
        text = result_file.decode(data)
        if text is None:
            raise UserError(self.env._("%s is not a text file, so its value is entered by hand.", name))
        file_format = column.format_id
        try:
            found = result_file.cells(
                text, DELIMITERS[file_format.delimiter], file_format.sample_column, column.column, self.sample_id.code
            )
        except KeyError as error:
            raise UserError(
                self.env._("%(file)s has no column %(column)s.", file=name, column=error.args[0])
            ) from error
        if not found:
            raise UserError(self.env._("%(file)s has no row for %(code)s.", file=name, code=self.sample_id.code))
        if len(found) > 1:
            raise UserError(
                self.env._(
                    "%(file)s has %(count)s rows for %(code)s, on lines %(lines)s: enter the result yourself.",
                    file=name,
                    count=len(found),
                    code=self.sample_id.code,
                    lines=", ".join(str(cell.line) for cell in found),
                )
            )
        return found[0]

    def _read_in_result_unit(self, value, unit):
        """The value read in the column's unit, converted to the result's; a column without a unit is in the result's."""
        target = self.unit_id
        if not unit or not target or unit == target:
            return value
        if unit.category_id != target.category_id:
            raise UserError(
                self.env._(
                    "The column's unit %(unit)s does not convert to the result's unit %(target)s.",
                    unit=unit.name,
                    target=target.name,
                )
            )
        return round(value * unit.factor / target.factor, CONVERTED_DIGITS)
