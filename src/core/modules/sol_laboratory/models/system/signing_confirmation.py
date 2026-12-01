from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_MIXIN,
    MODEL_PERSON,
    MODEL_SIGNING_CONFIRMATION,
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

    @api.model
    def _open(self, document):
        """The code step that signs the document once the person enters a good code."""
        step = self.create({"document_model": document._name, "document_id": document.id})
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
        if not self.code:
            self.error = self.env._("Enter the code your signing authenticator shows now.")
            return self._action()
        if error := person._signing_try_code(self.code):
            # Shown on the step again rather than raised, so the count of wrong codes is kept.
            self.write({"code": False, "error": error.args[0]})
            return self._action()
        if not self.document_model:
            return {"type": "ir.actions.act_window_close"}
        if not self.document_id:
            raise UserError(self.env._("This action does not sign."))
        try:
            document = model_as(self.env, self.document_model, self.env[MODEL_APPROVAL_MIXIN]).browse(self.document_id)
        except (KeyError, TypeError):
            raise UserError(self.env._("This action does not sign.")) from None
        return document.action_sign() or {"type": "ir.actions.act_window_close"}
