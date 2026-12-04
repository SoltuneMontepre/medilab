from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.sol_laboratory.constants.models import MODEL_LEGAL_RECORD_FILE_MIXIN

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_legal_record_file_mixin as LegalRecordFileMixinBase
else:
    LegalRecordFileMixinBase = object

PDF_SIGNATURE = b"%PDF-"


# Keeps the PDF of a legal record, such as a regulation, and says when it is missing.
class LegalRecordFileMixin(models.AbstractModel, LegalRecordFileMixinBase):
    _name = MODEL_LEGAL_RECORD_FILE_MIXIN
    _description = "Legal Record File"

    if not TYPE_CHECKING:
        # The PDF of the document itself, as issued.
        document_file = fields.Binary(string="Document", attachment=True, copy=False)
        # File name of the PDF.
        document_filename = fields.Char(string="Document File Name", copy=False)
        # True while the record has no PDF: the laboratory may not work under a document it cannot show.
        document_missing = fields.Boolean(compute="_compute_document_missing", store=True)

    @api.depends("document_file")
    def _compute_document_missing(self):
        for record in self:
            record.document_missing = not record.document_file

    @api.constrains("document_file")
    def _check_document_is_pdf(self):
        for record in self:
            if record.document_file and not record.document_file.content.startswith(PDF_SIGNATURE):
                raise ValidationError(self.env._("The document of %s must be a PDF file.", record.display_name))
