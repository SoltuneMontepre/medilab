import hashlib
import logging
from datetime import timedelta
from typing import TYPE_CHECKING, cast

from odoo import api, fields, models
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PERMISSION_MIXIN,
    MODEL_SIGNING_CERTIFICATE,
    MODEL_SIGNING_TRANSACTION,
)
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_laboratory.services.pdf_signing import PreparedPdf, certificate_chain, finish_pdf, prepare_pdf

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_digital_signing_mixin as SigningDocument
    from medilab_model_types import Model_medilab_signing_transaction as SigningTransactionBase
else:
    SigningTransactionBase = object

_logger = logging.getLogger(__name__)


# Giao Dịch Ký Số
class SigningTransaction(models.Model, SigningTransactionBase):
    _name = MODEL_SIGNING_TRANSACTION
    _inherit = [MODEL_PERMISSION_MIXIN]
    _description = "Signing Transaction"
    _order = "id"
    # A signing started on Medilab Mobile keeps one while the certificate holder confirms it in the VNPT SmartCA app;
    # it is never created or edited on the screen.
    _permission_actions = ("read",)

    if not TYPE_CHECKING:
        # Technical name of the model of the document being signed, such as medilab.test.report.
        document_model = fields.Char(string="Document Type", required=True, readonly=True)
        # Id of the document being signed.
        document_id = fields.Integer(string="Document ID", required=True, readonly=True)
        # Version of the document whose PDF is being signed.
        document_version = fields.Integer(required=True, readonly=True)
        # SHA-256 of the unsigned PDF, which tells whether the document still signs the same PDF.
        source_hash = fields.Char(string="Source SHA-256", required=True, readonly=True)
        # The laboratory's certificate the signing names.
        certificate_id = fields.Many2one(
            MODEL_SIGNING_CERTIFICATE, string="Certificate", required=True, readonly=True, ondelete="restrict"
        )
        # The PDF with its empty signature field, which the signature VNPT SmartCA returns fills.
        prepared_pdf = fields.Binary(string="Prepared PDF", required=True, readonly=True, attachment=True)
        # Offset in the prepared PDF where the hexadecimal contents of the signature start.
        contents_start = fields.Integer(required=True, readonly=True)
        # Offset in the prepared PDF where the hexadecimal contents of the signature end.
        contents_end = fields.Integer(required=True, readonly=True)
        # DER of the CMS signed attributes whose SHA-256 VNPT SmartCA signs.
        signed_attributes = fields.Binary(required=True, readonly=True, attachment=False)
        # The id MediLab gave the signing, which its status is checked by.
        transaction_id = fields.Char(string="Transaction ID", required=True, readonly=True)
        # The code VNPT SmartCA gave the signing, which opens it in the VNPT SmartCA app.
        tran_code = fields.Char(string="Transaction Code", required=True, readonly=True)
        # When VNPT SmartCA stops waiting for the certificate holder's confirmation.
        expires_at = fields.Datetime(required=True, readonly=True)

    _version_unique = models.Constraint(
        "UNIQUE(document_model, document_id, document_version)",
        "A document version waits for one signing in the VNPT SmartCA app.",
    )

    @api.model
    def _of(self, document):
        """The signing of the document's current version that waits in the VNPT SmartCA app."""
        return self.sudo().search(
            [
                ("document_model", "=", document._name),
                ("document_id", "=", document.id),
                ("document_version", "=", document.document_version),
            ],
            limit=1,
        )

    @api.model
    def _send(self, document, pdf, certificate, client):
        """Send the signing of the document's PDF to the certificate holder's VNPT SmartCA app and keep it, with what
        finishing it needs, until it is checked. It replaces a signing of the same version sent before."""
        prepared = prepare_pdf(pdf, certificate_chain(certificate.certificate_chain))
        sent = client.send_hash(
            certificate.credential_id,
            prepared.digest,
            document.display_name,
            document._digital_signing_description(),
        )
        self._of(document).unlink()
        return self.sudo().create(
            {
                "document_model": document._name,
                "document_id": document.id,
                "document_version": document.document_version,
                "source_hash": hashlib.sha256(pdf).hexdigest(),
                "certificate_id": certificate.id,
                "prepared_pdf": BinaryBytes(prepared.pdf),
                "contents_start": prepared.hex_start,
                "contents_end": prepared.hex_end,
                "signed_attributes": BinaryBytes(prepared.attributes),
                "transaction_id": sent.transaction_id,
                "tran_code": sent.tran_code,
                "expires_at": fields.Datetime.now() + timedelta(seconds=sent.expired_in),
            }
        )

    def _signs(self, pdf):
        """True when the signing covers this unsigned PDF."""
        self.ensure_one()
        return self.source_hash == hashlib.sha256(pdf).hexdigest()

    def _expired(self):
        self.ensure_one()
        return not self.expires_at or self.expires_at <= fields.Datetime.now()

    def _signed_pdf(self, signature):
        """The prepared PDF filled with the signature VNPT SmartCA returned."""
        self.ensure_one()
        prepared = PreparedPdf(
            pdf=bytes(self.prepared_pdf or b""),
            hex_start=self.contents_start,
            hex_end=self.contents_end,
            attributes=bytes(self.signed_attributes or b""),
        )
        return finish_pdf(prepared, certificate_chain(self.certificate_id.certificate_chain), signature)

    def _document(self):
        self.ensure_one()
        if self.document_model not in self.env:
            return None
        document = dynamic_model(self.sudo().env, self.document_model).browse(self.document_id)
        return cast("SigningDocument", document) if document.exists() else None

    @api.model
    def _check_waiting(self):
        """Check every signing that waits in the VNPT SmartCA app once, so a document is finished, refused or retried
        when nobody checks it from the phone."""
        for transaction in self.sudo().search([]):
            document = transaction._document()
            try:
                with self.env.cr.savepoint():
                    if document is None or document.document_version != transaction.document_version:
                        transaction.unlink()
                    else:
                        document._digital_signing_check()
            except Exception:
                _logger.exception("The VNPT SmartCA signing %s could not be checked", transaction.transaction_id)
