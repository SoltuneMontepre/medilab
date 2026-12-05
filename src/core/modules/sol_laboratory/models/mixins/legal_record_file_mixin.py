import io
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.pdf import PdfReader, PdfReadError

from odoo.addons.sol_laboratory.constants.models import MODEL_LEGAL_RECORD_FILE_MIXIN

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_legal_record_file_mixin as LegalRecordFileMixinBase
else:
    LegalRecordFileMixinBase = object


# Keeps the PDF of a legal record, such as a regulation, and says when it is missing.
class LegalRecordFileMixin(models.AbstractModel, LegalRecordFileMixinBase):
    _name = MODEL_LEGAL_RECORD_FILE_MIXIN
    _description = "Legal Record File"

    if not TYPE_CHECKING:
        # The PDF of the document itself, as issued.
        document_file = fields.Binary(string="Document", attachment=True, copy=False)
        # File name of the PDF.
        document_filename = fields.Char(string="Document File Name", copy=False)
        # Checksum of the PDF, so the history notes each replacement of the file without keeping its content.
        document_checksum = fields.Char(string="Document Checksum", copy=False, readonly=True)
        # True while the record has no PDF: the laboratory may not work under a document it cannot show.
        document_missing = fields.Boolean(compute="_compute_document_missing", store=True)

    @api.depends("document_file")
    def _compute_document_missing(self):
        for record in self:
            record.document_missing = not record.document_file

    @api.constrains("document_file")
    def _check_document_is_pdf(self):
        for record in self:
            if record.document_file and not _is_pdf(record.document_file.content):
                raise ValidationError(self.env._("The document of %s must be a PDF file.", record.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        # An explicit empty checksum also overrides a context default, so the creation's history never shows one.
        vals_list = [{**vals, "document_checksum": False} for vals in vals_list]
        records = super().create(vals_list)
        # Also clears a checksum a context default gave a record saved without its file.
        records._note_document_checksum()
        return records

    def write(self, vals):
        # Only the checksum of the saved file is kept; a value a caller sends is ignored.
        vals = _without_checksum(vals)
        result = super().write(vals)
        if "document_file" in vals:
            self._note_document_checksum()
        return result

    def _note_document_checksum(self):
        # The checksum only follows the file the person just saved, so it is written with full rights: a role that may
        # create a record but not edit one still saves it with its PDF.
        for record in self:
            checksum = record.document_file.checksum if record.document_file else False
            if record.document_checksum != checksum:
                super(LegalRecordFileMixin, record.sudo()).write({"document_checksum": checksum})


def _without_checksum(vals: dict) -> dict:
    return {key: value for key, value in vals.items() if key != "document_checksum"}


def _is_pdf(content: bytes) -> bool:
    """Whether the content reads as a PDF document with at least one page."""
    try:
        return bool(PdfReader(io.BytesIO(content), strict=False).pages)
    except (PdfReadError, ValueError, KeyError, TypeError, OSError):
        return False
