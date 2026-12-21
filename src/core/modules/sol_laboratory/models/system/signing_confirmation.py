from typing import TYPE_CHECKING, Literal

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_MIXIN,
    MODEL_HANDOVER_RECORD,
    MODEL_PERSON,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.services.model_lookup import model_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_signing_confirmation as SigningConfirmationBase
else:
    SigningConfirmationBase = object


# Xác Nhận Ký
class SigningConfirmation(models.TransientModel, SigningConfirmationBase):
    _name = MODEL_SIGNING_CONFIRMATION
    _description = "Signing Confirmation"

    if not TYPE_CHECKING:
        # Technical name of the model of the document to sign; empty when only opening the signing window.
        document_model = fields.Char(readonly=True)
        # Id of the document to sign.
        document_id = fields.Integer(readonly=True)
        # The code the person's signing authenticator shows.
        code = fields.Char()
        # Why the last code was refused.
        error = fields.Char(readonly=True)
        # The record and the effect the signer is about to confirm.
        review_summary = fields.Text(readonly=True)
        # A warning the signer sees before confirming the action.
        review_warning = fields.Text(readonly=True)
        # When the reviewed record was last changed.
        reviewed_write_date = fields.Char(readonly=True)
        # True when the code issues a test report whose digital signing VNPT SmartCA failed with its MediLab signatures.
        issue_with_signing_code = fields.Boolean(readonly=True)
        # True while the signer needs to enter a fresh code for this review.
        review_needs_code = fields.Boolean(compute="_compute_review_needs_code")

    @api.depends("review_summary")
    @api.depends_context("uid")
    def _compute_review_needs_code(self):
        person = self.env[MODEL_PERSON]._current()
        needs_code = not person or not person._signing_window_open()
        for step in self:
            step.review_needs_code = not step.review_summary or needs_code

    @api.model
    def _open(self, document, warning: str | Literal[False] = False, issue_with_signing_code=False):
        """The code step that signs the document once the person enters a good code, or for a handover record opens
        the customer's signing screen; for a test report VNPT SmartCA could not sign, it issues the report."""
        step = self.create(
            {
                "document_model": document._name,
                "document_id": document.id,
                "review_warning": warning,
                "issue_with_signing_code": issue_with_signing_code,
            }
        )
        return step._action()

    @api.model
    def _open_review(self, document, summary: str, warning: str | Literal[False] = False):
        document._approval_check_actor()
        self.env[MODEL_PERSON]._current()._signing_check_ready()
        step = self.create(
            {
                "document_model": document._name,
                "document_id": document.id,
                "review_summary": summary,
                "review_warning": warning,
                "reviewed_write_date": str(document["write_date"]),
            }
        )
        return step._action()

    def _action(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Confirm Your Signature"),
            "res_model": self._name,
            "res_id": self.id,
            "views": [[False, "form"]],
            "target": "new",
            "context": self.env.context,
        }

    def action_confirm(self):
        self.ensure_one()
        person = self.env[MODEL_PERSON]._current()
        if not person:
            raise UserError(self.env._("Only a person of the laboratory signs documents."))
        if not self.review_summary or not person._signing_window_open():
            if not self.code:
                self.error = self.env._("Enter the code your signing authenticator shows now.")
                return self._action()
            if error := person._signing_try_code(self.code):
                # Shown on the step again rather than raised, so the count of wrong codes is kept.
                self.write({"code": False, "error": error.args[0]})
                return self._action()
        return self._confirm_document()

    def _confirm_document(self):
        if not self.document_model:
            return {"type": "ir.actions.act_window_close"}
        if not self.document_id:
            raise UserError(self.env._("This action does not sign."))
        if self.issue_with_signing_code:
            report = self.env[MODEL_TEST_REPORT].browse(self.document_id).exists()
            if self.document_model != MODEL_TEST_REPORT or not report:
                raise UserError(self.env._("This action does not sign."))
            report.action_issue_with_signing_code()
            return {"type": "ir.actions.act_window_close"}
        if self.document_model == MODEL_HANDOVER_RECORD:
            # The staff member confirmed before the customer signs, so the customer's signing screen opens next.
            record = self.env[MODEL_HANDOVER_RECORD].browse(self.document_id).exists()
            if not record:
                raise UserError(self.env._("This action does not sign."))
            return record.action_open_customer_signing()
        try:
            document = model_as(self.env, self.document_model, self.env[MODEL_APPROVAL_MIXIN]).browse(self.document_id)
        except (KeyError, TypeError):
            raise UserError(self.env._("This action does not sign.")) from None
        if self.review_summary and str(document["write_date"]) != self.reviewed_write_date:
            raise UserError(self.env._("This record changed. Open the confirmation again to review it."))
        return document.action_sign() or {"type": "ir.actions.act_window_close"}
