import secrets
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_date
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.approvals import STATE_APPLIED, STATE_APPROVED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_DIGITAL_SIGNATURE,
    MODEL_IR_ACTIONS_REPORT,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.signing import VERIFICATION_QR_PIXELS, VERIFICATION_TOKEN_BYTES, VERIFY_PATH
from odoo.addons.sol_laboratory.models.testing.test_report import CURRENT_STATUSES, ISSUED_STATUSES, file_stem
from odoo.addons.sol_laboratory.services.public_url import public_base_url

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportBase
else:
    TestReportBase = object


# Phiếu Kết Quả: its own address on the public verification page, which the QR code on its PDF opens, so whoever holds
# the printed report sees the PDF the laboratory issued.
class TestReport(models.Model, TestReportBase):
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        # Random value of the report's verification address, of 128 bits, never derived from its number.
        verification_token = fields.Char(required=True, readonly=True, copy=False, groups="base.group_user")

    _verification_token_unique = models.Constraint(
        "UNIQUE(verification_token)", "The verification address of a test report must be unique."
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals["verification_token"] = secrets.token_urlsafe(VERIFICATION_TOKEN_BYTES)
        return super().create(vals_list)

    def _verification_url(self):
        """The public address of the report's verification page."""
        self.ensure_one()
        return f"{public_base_url(self.env)}{VERIFY_PATH}/{self.sudo().verification_token}"

    def _verification_qr(self):
        """The PNG of the QR code of the report's verification address."""
        self.ensure_one()
        return self.env[MODEL_IR_ACTIONS_REPORT].barcode(
            "QR", self._verification_url(), width=VERIFICATION_QR_PIXELS, height=VERIFICATION_QR_PIXELS, barLevel="M"
        )

    def _verification_qr_image(self):
        """The QR code as the printed report's images are: a binary that knows its mimetype, which Odoo reads when it
        prints a PDF."""
        return BinaryBytes(self._verification_qr())

    @api.model
    def _by_verification_token(self, token):
        """The report whose verification address holds the token; none for any other value."""
        if not token or not isinstance(token, str):
            return self.browse()
        return self.sudo().search([("verification_token", "=", token)], limit=1)

    def _verification_values(self):
        """What the report's verification page shows a visitor in their language: nothing but that it is not issued
        until it is, then its number, issue date and status, the checks of its stored PDF when that is digitally signed,
        the code of the approved change request correcting it, and the number of the report that replaced it."""
        report = self.sudo()
        if not report:
            return {"found": False}
        if report.status not in ISSUED_STATUSES:
            return {"found": True, "issued": False}
        replacement = report.search([("replaces_id", "=", report.id)], limit=1) if report.status == "replaced" else None
        checks = self.env[MODEL_DIGITAL_SIGNATURE]._verify_file(bytes(report.attachment_id.raw))
        return {
            "found": True,
            "issued": True,
            "number": report.code,
            "issued_on": format_date(self.env, report._report_day()),
            # A report sent to the customer shows as issued: the page tells nothing of its delivery.
            "status": dict(report._fields["status"]._description_selection(self.env))[
                "issued" if report.status in CURRENT_STATUSES else report.status
            ],
            "replacement": replacement.code if replacement else "",
            "correction": report._verification_correction(),
            "checks": checks if checks["signed"] else None,
            "pdf_url": f"{VERIFY_PATH}/{report.verification_token}/pdf",
        }

    def _verification_correction(self):
        """The code of the change request approved on the report while the report is current, which is until the
        replacement the request makes is issued; empty when no approved request corrects it."""
        if self.status not in CURRENT_STATUSES:
            return ""
        request = (
            self.env[MODEL_CHANGE_REQUEST]
            .sudo()
            .search(
                [
                    ("document_model", "=", self._name),
                    ("document_id", "=", self.id),
                    ("status", "in", (STATE_APPROVED, STATE_APPLIED)),
                ],
                limit=1,
            )
        )
        return request.code or ""

    def _verification_pdf(self):
        """The stored PDF the verification page offers, with its file name; None until the report is issued."""
        report = self.sudo()
        if not report or report.status not in ISSUED_STATUSES or not report.attachment_id:
            return None
        return bytes(report.attachment_id.raw), f"{file_stem(report.code)}.pdf"
