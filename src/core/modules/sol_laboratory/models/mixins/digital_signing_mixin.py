import hashlib
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.approvals import DECISION_SIGNED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_MIXIN,
    MODEL_DIGITAL_SIGNATURE,
    MODEL_DIGITAL_SIGNING_MIXIN,
    MODEL_IR_ACTIONS_REPORT,
    MODEL_IR_ATTACHMENT,
    MODEL_JOB_ITEM,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SCHEDULED_JOB,
    MODEL_SIGNING_CERTIFICATE,
    MODEL_SIGNING_TRANSACTION,
)
from odoo.addons.sol_laboratory.constants.signing import (
    DIGITAL_SIGNING_JOB,
    SIGNING_EXPIRED,
    SIGNING_REFUSED,
    SIGNING_SIGNED,
    SIGNING_WAITING,
    UNSIGNED_PRINT_CONTEXT,
)
from odoo.addons.sol_laboratory.services.pdf_signing import certificate_chain, check_pdf, sign_pdf
from odoo.addons.sol_laboratory.services.signing_confirmation import SIGNING_DEVICE
from odoo.addons.sol_laboratory.services.vnpt_smartca_client import (
    VnptSmartcaError,
    VnptSmartcaExpired,
    VnptSmartcaRejected,
    VnptSmartcaWaiting,
    vnpt_smartca_client,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_digital_signing_mixin as DigitalSigningMixinBase
else:
    DigitalSigningMixinBase = object

# Statuses of a signing job item that still waits: to be tried, being tried, or given up until someone retries it.
QUEUED_STATUSES = ("pending", "running", "failed")
NOT_IN_OPERATOR = "not in"


# Ký số: a fully signed document prints as the PDF VNPT SmartCA signed.
class DigitalSigningMixin(models.AbstractModel, DigitalSigningMixinBase):
    _name = MODEL_DIGITAL_SIGNING_MIXIN
    # Only a document signed through an approval chain is digitally signed.
    _inherit = [MODEL_APPROVAL_MIXIN]
    _description = "Digital Signing"
    # External id of the report whose PDF VNPT SmartCA signs once the document is fully signed.
    _digital_signing_report = None

    if not TYPE_CHECKING:
        # The digital signature of the document's current version; empty until VNPT SmartCA signed its PDF.
        digital_signature_id = fields.Many2one(
            MODEL_DIGITAL_SIGNATURE,
            compute="_compute_digital_signature",
            compute_sudo=True,
            search="_search_digital_signature_id",
        )
        # When VNPT SmartCA signed the PDF of the current version.
        digital_signed_at = fields.Datetime(
            related="digital_signature_id.signed_at",
            depends=["digital_signature_id.signed_at"],
            string="Digitally Signed At",
        )
        # True when the signing of the document's PDF waits in the signing job's queue or in the VNPT SmartCA app.
        digital_signing_pending = fields.Boolean(compute="_compute_digital_signature", compute_sudo=True)

    @api.depends("document_version")
    def _compute_digital_signature(self):
        signatures = (
            self.env[MODEL_DIGITAL_SIGNATURE]
            .sudo()
            .search([("document_model", "=", self._name), ("document_id", "in", self.ids)])
        )
        queued = set(
            self.env[MODEL_JOB_ITEM]
            .sudo()
            .search(
                [
                    ("job_id.key", "=", DIGITAL_SIGNING_JOB),
                    ("document_model", "=", self._name),
                    ("document_id", "in", self.ids),
                    ("status", "in", QUEUED_STATUSES),
                ]
            )
            .mapped("item_key")
        )
        queued |= {
            f"{transaction.document_model}:{transaction.document_id}:{transaction.document_version}"
            for transaction in self.env[MODEL_SIGNING_TRANSACTION]
            .sudo()
            .search([("document_model", "=", self._name), ("document_id", "in", self.ids)])
        }
        enabled = self._digital_signing_enabled()
        for document in self:
            document.digital_signature_id = signatures.filtered(
                lambda signature, document=document: (
                    signature.document_id == document.id and signature.document_version == document.document_version
                )
            )[:1]
            document.digital_signing_pending = bool(
                enabled
                and document.id
                and not document.digital_signature_id
                and document._digital_signing_key() in queued
            )

    @api.model
    def _search_digital_signature_id(self, operator, value):
        if operator == "=?":
            if not value:
                return []
            operator = "="

        if operator in ("=", "!="):
            values = [value] if value else []
            includes_false = not value
        elif operator in ("in", NOT_IN_OPERATOR):
            values = list(value or [])
            includes_false = False in values
            values = [value for value in values if value]
        else:
            raise NotImplementedError(f"Searching {self._name}.digital_signature_id with {operator!r} is unsupported")

        signatures = (
            self.env[MODEL_DIGITAL_SIGNATURE].sudo().search([("document_model", "=", self._name), ("id", "in", values)])
        )
        matching_ids = self._current_signature_document_ids(signatures)

        if operator in ("=", "in"):
            if not includes_false:
                return [("id", "in", sorted(matching_ids))]
            active_ids = self._current_signature_document_ids(
                self.env[MODEL_DIGITAL_SIGNATURE].sudo().search([("document_model", "=", self._name)])
            )
            return ["|", ("id", "in", sorted(matching_ids)), ("id", NOT_IN_OPERATOR, sorted(active_ids))]

        if includes_false:
            active_ids = self._current_signature_document_ids(
                self.env[MODEL_DIGITAL_SIGNATURE].sudo().search([("document_model", "=", self._name)])
            )
            return [("id", "in", sorted(active_ids - matching_ids))]
        return [("id", NOT_IN_OPERATOR, sorted(matching_ids))]

    def _current_signature_document_ids(self, signatures):
        documents = self.sudo().browse(signatures.mapped("document_id")).exists()
        versions = {document.id: document.document_version for document in documents}
        return {
            signature.document_id
            for signature in signatures
            if versions.get(signature.document_id) == signature.document_version
        }

    @api.model
    def _digital_signing_enabled(self):
        return self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("digital_signing_enabled")

    def _digital_signing_fully_signed(self):
        """True when every level of the document's chain stands signed; a host that keeps its own status says it from
        there."""
        return self._approval_chain_fully_signed()

    def _approval_chain_fully_signed(self):
        self.ensure_one()
        levels = self._approval_levels()
        signed = self._approval_open_rows().filtered(lambda row: row.decision == DECISION_SIGNED)
        return bool(levels) and not (levels - signed.level_id)

    def _digital_signing_draft(self):
        """True when the document prints as a marked draft: it is still under approval."""
        self.ensure_one()
        return not self._digital_signing_fully_signed()

    def _digital_signing_filename(self):
        self.ensure_one()
        return f"{self.display_name}.pdf"

    def _digital_signing_key(self):
        self.ensure_one()
        return f"{self._name}:{self.id}:{self.document_version}"

    def _digital_signing_description(self):
        """What the VNPT SmartCA app shows the certificate holder about the signing: the document's name."""
        self.ensure_one()
        return self.display_name

    def _digital_signing_start(self):
        """Sign the PDF of each fully signed document now. Signed on Medilab Mobile, a signing the certificate holder
        confirms in the VNPT SmartCA app is sent without waiting, and the phone or the signing job checks it. When VNPT
        SmartCA fails, the approval stands: the signing is queued for the signing job and the user is told. A signing
        the certificate holder refused is not retried until a person asks for it."""
        from_phone = SIGNING_DEVICE.get() is not None
        for document in self.sudo():
            try:
                with self.env.cr.savepoint():
                    if not (from_phone and document._digital_signing_send()):
                        document._digital_sign()
            except VnptSmartcaWaiting:
                continue
            except VnptSmartcaRejected as error:
                document._digital_signing_refused(error)
                self.env.user._bus_send(
                    "simple_notification",
                    {
                        "type": "warning",
                        "sticky": True,
                        "message": self.env._(
                            "%s is approved, but the certificate holder refused its digital signature in the VNPT "
                            "SmartCA app. It is not retried automatically; use Retry Digital Signing to ask again.",
                            document.display_name,
                        ),
                    },
                )
            except VnptSmartcaError as error:
                document._digital_signing_failed(error)

    def _digital_signing_failed(self, error):
        """Queue the signing VNPT SmartCA failed when the document became fully signed, and tell the user."""
        self.ensure_one()
        self._digital_signing_queue(error)
        self.env.user._bus_send(
            "simple_notification",
            {
                "type": "warning",
                "sticky": True,
                "message": self.env._(
                    "%s is approved, but VNPT SmartCA could not sign its PDF. It is retried automatically.",
                    self.display_name,
                ),
            },
        )

    def _digital_signing_send(self):
        """Send the signing of the document's PDF to the certificate holder's VNPT SmartCA app and keep it waiting for
        their confirmation; False when the subscriber signs at once, with SmartCA TH."""
        self.ensure_one()
        client = vnpt_smartca_client()
        if client.automatic:
            return False
        pdf = self._digital_signing_source()
        certificate = self.env[MODEL_SIGNING_CERTIFICATE]._signing()
        self.env[MODEL_SIGNING_TRANSACTION]._send(self, pdf, certificate, client)
        self._audit(
            "integration",
            self.env._("VNPT SmartCA asked the certificate holder to confirm the signing in the VNPT SmartCA app"),
        )
        self.invalidate_recordset(["digital_signing_pending"])
        return True

    def _digital_signing_check(self):
        """Check the signing of the document that waits in the VNPT SmartCA app once, and finish it: signed and stored,
        refused, expired and queued as an outage, or still waiting. None when no signing of the document waits in the
        app. A check that finds the signing being checked elsewhere answers it waits, so it is finished once."""
        self.ensure_one()
        transaction = self.env[MODEL_SIGNING_TRANSACTION]._of(self)
        if not transaction:
            return None
        if not self._digital_signing_waits(transaction):
            transaction.unlink()
            return None
        if not transaction.try_lock_for_update():
            return SIGNING_WAITING
        try:
            signature = vnpt_smartca_client().check_signing(transaction.transaction_id)
        except VnptSmartcaRejected as error:
            transaction.unlink()
            self._digital_signing_refused(error)
            return SIGNING_REFUSED
        except VnptSmartcaError as error:
            # A check that cannot reach VNPT SmartCA leaves the signing waiting until it expires.
            if not isinstance(error, VnptSmartcaExpired) and not transaction._expired():
                return SIGNING_WAITING
            transaction.unlink()
            self._digital_signing_queue(error)
            return SIGNING_EXPIRED
        if not signature:
            if not transaction._expired():
                return SIGNING_WAITING
            transaction.unlink()
            self._digital_signing_queue(
                VnptSmartcaExpired("The certificate holder did not confirm the signing in the VNPT SmartCA app")
            )
            return SIGNING_EXPIRED
        try:
            with self.env.cr.savepoint():
                self._digital_signing_verified(transaction._signed_pdf(signature), transaction.certificate_id)
        except VnptSmartcaError as error:
            transaction.unlink()
            self._digital_signing_queue(error)
            return SIGNING_EXPIRED
        transaction.unlink()
        return SIGNING_SIGNED

    def _digital_signing_waits(self, transaction):
        """True when the document still waits for the PDF the signing sent to the app covers."""
        if not self.digital_signing_pending:
            return False
        try:
            return transaction._signs(self._digital_signing_source())
        except UserError:
            return False

    def _digital_signing_queue(self, error):
        """Queue the signing VNPT SmartCA failed for the signing job, which retries it."""
        self.ensure_one()
        self._audit("error", self.env._("VNPT SmartCA did not sign the PDF: %s", error))
        self.env[MODEL_SCHEDULED_JOB].queue(DIGITAL_SIGNING_JOB, self._digital_signing_key(), document=self)
        self.invalidate_recordset(["digital_signing_pending"])

    def action_retry_digital_signing(self):
        self.ensure_one()
        self.check_access("read")
        if not self.digital_signing_pending:
            raise UserError(self.env._("%s has no PDF waiting for its digital signature.", self.display_name))
        # A signing waiting in the VNPT SmartCA app is checked first; an expired one is sent again below.
        state = self.sudo()._digital_signing_check()
        if state == SIGNING_SIGNED:
            return True
        if state == SIGNING_REFUSED:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "sticky": True,
                    "message": self._digital_signing_refusal_error().args[0],
                },
            }
        try:
            self.sudo()._digital_sign()
        except VnptSmartcaWaiting as error:
            raise self._digital_signing_waiting_error() from error
        except VnptSmartcaRejected as error:
            self.sudo()._digital_signing_refused_apart(error)
            raise self._digital_signing_refusal_error() from error
        except VnptSmartcaError as error:
            raise UserError(self.env._("VNPT SmartCA could not sign the PDF. It is retried automatically.")) from error
        return True

    def _digital_signing_refused(self, error):
        """Stop the signing the certificate holder refused: its queued item fails for good, which alerts the
        administrator, so the signing job does not ask the holder again."""
        self.ensure_one()
        self._audit("error", self.env._("VNPT SmartCA did not sign the PDF: %s", error))
        item = self.env[MODEL_SCHEDULED_JOB].queue(DIGITAL_SIGNING_JOB, self._digital_signing_key(), document=self)
        item._fail(str(error))
        item.job_id._item_failed(item)
        self.invalidate_recordset(["digital_signing_pending"])

    def _digital_signing_refused_apart(self, error):
        # The error shown next rolls the request back, so the refusal is recorded in a transaction of its own.
        with self.env.registry.cursor() as cr:
            self.with_env(self.env(cr=cr))._digital_signing_refused(error)

    def _digital_signing_waiting_error(self):
        return UserError(
            self.env._(
                "The certificate holder has not confirmed the digital signature of %s in the VNPT SmartCA app yet. It "
                "is finished once they confirm it.",
                self.display_name,
            )
        )

    def _digital_signing_refusal_error(self):
        return UserError(
            self.env._(
                "The certificate holder refused the digital signature of %s in the VNPT SmartCA app. It is not retried "
                "automatically; use Retry Digital Signing to ask again.",
                self.display_name,
            )
        )

    def _digital_signed_pdf(self):
        """The digitally signed PDF of the fully signed document, signed now when it has none yet."""
        self.ensure_one()
        try:
            signature = self.sudo()._digital_sign()
        except VnptSmartcaWaiting as error:
            raise self._digital_signing_waiting_error() from error
        except VnptSmartcaRejected as error:
            self.sudo()._digital_signing_refused_apart(error)
            raise self._digital_signing_refusal_error() from error
        except VnptSmartcaError as error:
            raise UserError(
                self.env._(
                    "VNPT SmartCA could not sign the PDF of %s. It is retried automatically; print it again later.",
                    self.display_name,
                )
            ) from error
        return bytes(signature.attachment_id.raw)

    def _digital_sign(self):
        """Have VNPT SmartCA sign the PDF of the document's current version, store it and return its digital signature;
        a version already signed returns the one it has."""
        self.ensure_one()
        if self.digital_signature_id:
            return self.digital_signature_id
        pdf = self._digital_signing_source()
        transaction = self.env[MODEL_SIGNING_TRANSACTION]._of(self)
        if transaction and transaction._signs(pdf):
            raise VnptSmartcaWaiting("The signing waits for the certificate holder in the VNPT SmartCA app")
        # A signing sent for a PDF the document no longer signs is not finished.
        transaction.unlink()
        client = vnpt_smartca_client()
        certificate = self.env[MODEL_SIGNING_CERTIFICATE]._signing()
        chain = certificate_chain(certificate.certificate_chain)
        description = self._digital_signing_description()
        signed = sign_pdf(
            pdf,
            chain,
            lambda digest: client.sign_hash(certificate.credential_id, digest, self.display_name, description),
        )
        return self._digital_signing_verified(signed, certificate)

    def _digital_signing_verified(self, signed, certificate):
        """Store the PDF VNPT SmartCA signed once the certificate verifies its signature."""
        check = check_pdf(signed)
        leaf = certificate_chain(certificate.certificate_chain)[0]
        if not (check and check.signature_valid and check.certificate == leaf):
            raise VnptSmartcaError(
                f"VNPT SmartCA returned a signature the certificate {certificate.name} does not verify"
            )
        return self._digital_signing_store(signed, certificate)

    def _digital_signing_source(self):
        """The unsigned PDF VNPT SmartCA signs: the document's report, rendered now. A host that keeps a reviewed PDF
        returns that one."""
        self.ensure_one()
        pdf, _report_type = (
            self.env[MODEL_IR_ACTIONS_REPORT]
            .with_context(**{UNSIGNED_PRINT_CONTEXT: True})
            ._render_qweb_pdf(self._digital_signing_report, self.ids)
        )
        return pdf

    def _digital_signing_store(self, pdf, certificate):
        """Store the PDF VNPT SmartCA signed with the certificate as the document's digital signature."""
        self.ensure_one()
        attachment = (
            self.env[MODEL_IR_ATTACHMENT]
            .sudo()
            .create(
                {
                    "name": self._digital_signing_filename(),
                    "raw": pdf,
                    "mimetype": "application/pdf",
                    "res_model": self._name,
                    "res_id": self.id,
                }
            )
        )
        signature = (
            self.env[MODEL_DIGITAL_SIGNATURE]
            .sudo()
            .create(
                {
                    "document_model": self._name,
                    "document_id": self.id,
                    "document_version": self.document_version,
                    "certificate_id": certificate.id,
                    "attachment_id": attachment.id,
                    "signed_at": fields.Datetime.now(),
                    "file_hash": hashlib.sha256(pdf).hexdigest(),
                }
            )
        )
        self._audit("integration", self.env._("VNPT SmartCA signed the PDF with the certificate %s", certificate.name))
        self.invalidate_recordset(["digital_signature_id", "digital_signing_pending"])
        self._digital_signing_done(signature)
        return signature

    def _digital_signing_done(self, signature):
        # Called once VNPT SmartCA signed the PDF; hosts use the signed file here, such as to deliver it.
        pass
