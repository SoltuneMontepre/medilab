import hashlib
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ATTACHMENT,
    MODEL_LABORATORY_CONTENT,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.models.testing.test_report import file_stem
from odoo.addons.sol_laboratory.services import report_docx, report_stamp

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report_candidate as TestReportCandidateStampBase
else:
    TestReportCandidateStampBase = object


# Bản PDF Chờ Duyệt: the box of the report's own signatures on the PDF, and the PDF with them stamped in it once the
# report's last level signs.
class TestReportCandidateStamp(models.Model, TestReportCandidateStampBase):
    _name = MODEL_TEST_REPORT_CANDIDATE
    _inherit = MODEL_TEST_REPORT_CANDIDATE

    if not TYPE_CHECKING:
        # Index, from 0, of the page holding the box of the report's own signatures; empty for a migrated PDF.
        signature_box_page = fields.Integer(readonly=True)
        # The box on that page, in points from the page's bottom left corner: left,bottom,right,top.
        signature_box = fields.Char(readonly=True)
        # The PDF with the report's signatures stamped in the box, which is digitally signed and issued.
        stamped_attachment_id = fields.Many2one(
            MODEL_IR_ATTACHMENT, string="Stamped PDF", readonly=True, copy=False, ondelete="restrict"
        )
        # SHA-256 of the stamped PDF, in hexadecimal.
        stamped_sha256 = fields.Char(string="Stamped SHA-256", readonly=True, copy=False)

    _stamped_sha256_format = models.Constraint(
        "CHECK(stamped_sha256 IS NULL OR stamped_sha256 ~ '^[0-9a-f]{64}$')",
        "A SHA-256 is 64 hexadecimal digits.",
    )

    @api.model
    def _convert_report(self, docx, title):
        """Store the filled DOCX of a report and convert it to PDF, and return its stored content and the PDF. The
        approvers and the box of the report's signatures print on one page: when the PDF starts them on another page
        than the box, or draws the box into the bottom margin, they start a new page and that document is stored and
        converted instead."""
        contents = self.env[MODEL_LABORATORY_CONTENT]
        content = contents._store_bytes(docx)
        pdf = self._convert(content, title)
        marker = report_docx.signing_marker(docx)
        if not marker:
            return content, pdf
        if self._signatures_split(docx, pdf, marker):
            first = content
            content = contents._store_bytes(report_docx.with_signatures_on_new_page(docx))
            pdf = self._convert(content, title)
            if first != content:
                # Nothing refers to the document converted first, unless a version holds the same bytes.
                first._remove_for_retention()
        return content, report_stamp.without_start_marker(pdf, marker)

    @api.model
    def _signatures_split(self, docx, pdf, marker):
        """True when the PDF does not print the box of the report's signatures whole on the page the marker shows they
        start on."""
        start = report_stamp.start_page(pdf, marker)
        if start is None:
            return False
        try:
            page, box = report_stamp.find_box(pdf, report_stamp.MARKER_PREFIX)
        except report_stamp.SignatureBoxMissing:
            return False
        return page != start or box[1] < report_docx.box_bottom_margin(docx)

    @api.model
    def _signature_box_values(self, report, pdf):
        """The box of the report's own signatures on a prepared PDF; refuses a PDF without it."""
        try:
            page, box = report_stamp.find_box(pdf, report_stamp.marker(report.id))
        except report_stamp.SignatureBoxMissing:
            raise UserError(
                self.env._(
                    "The prepared PDF has no box for the report's signatures; the template version needs its "
                    "report_signatures binding as a paragraph of its own."
                )
            ) from None
        return {"signature_box_page": page, "signature_box": ",".join(str(value) for value in box)}

    def _is_current(self):
        return bool(self.sudo().signature_box) and super()._is_current()

    def _stamp(self, signers):
        """Stamp the signers in the box of the candidate's PDF, in order, and keep the result as its stamped PDF."""
        self.ensure_one()
        candidate = self.sudo()
        candidate._clear_stamp()
        if not candidate.signature_box:
            raise UserError(
                self.env._(
                    "The prepared PDF has no box for the report's signatures; prepare the PDF again before signing."
                )
            )
        if not candidate.attachment_id or not candidate.attachment_id.raw:
            raise UserError(
                self.env._("The report's signatures could not be stamped on its PDF; prepare the PDF again.")
            )
        rows = [
            {
                "image": bytes(signer["image"].raw) if signer["image"] else None,
                "lines": [signer["name"], signer["level"], signer["signed_on"]],
            }
            for signer in signers
        ]
        try:
            box = tuple(float(value) for value in candidate.signature_box.split(","))
            pdf = report_stamp.stamp(bytes(candidate.attachment_id.raw), candidate.signature_box_page, box, rows)
        except (report_stamp.ReportStampFailed, ValueError):
            raise UserError(
                self.env._("The report's signatures could not be stamped on its PDF; prepare the PDF again.")
            ) from None
        attachment = (
            self.env[MODEL_IR_ATTACHMENT]
            .sudo()
            .create(
                {
                    "name": f"{file_stem(candidate.report_number)}-signed.pdf",
                    "raw": pdf,
                    "mimetype": "application/pdf",
                    "res_model": self._name,
                    "res_id": candidate.id,
                }
            )
        )
        candidate.write({"stamped_attachment_id": attachment.id, "stamped_sha256": hashlib.sha256(pdf).hexdigest()})

    def _clear_stamp(self):
        """The stamped PDF no longer applies, such as once a signature is withdrawn."""
        stamped = self.sudo().filtered("stamped_attachment_id")
        if stamped:
            attachments = stamped.stamped_attachment_id
            stamped.write({"stamped_attachment_id": False, "stamped_sha256": False})
            attachments.unlink()

    def _signed_pdf(self):
        """The PDF to digitally sign and issue: the stamped PDF with the report's signatures."""
        self.ensure_one()
        candidate = self.sudo()
        if not candidate.signature_box:
            raise UserError(
                self.env._(
                    "The prepared PDF has no box for the report's signatures; prepare the PDF again before signing."
                )
            )
        if not candidate.stamped_attachment_id:
            raise UserError(self.env._("The report's signatures are not stamped on its PDF yet."))
        return bytes(candidate.stamped_attachment_id.raw)
