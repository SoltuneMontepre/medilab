from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_SIGNING_CONFIRMATION
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_signing_confirmation as SigningConfirmationBase
else:
    SigningConfirmationBase = object


# Xác Nhận Ký
class SigningConfirmation(models.TransientModel, SigningConfirmationBase):
    _name = MODEL_SIGNING_CONFIRMATION
    _description = "Signing Confirmation"

    if not TYPE_CHECKING:
        # Technical name of the model of the document to sign.
        document_model = fields.Char(required=True, readonly=True)
        # Id of the document to sign.
        document_id = fields.Integer(required=True, readonly=True)
        # The method that signs the document once the code is good, such as action_sign.
        method = fields.Char(required=True, readonly=True)
        # The code the person's signing authenticator shows.
        code = fields.Char()
        # Why the last code was refused.
        error = fields.Char(readonly=True)

    @api.model
    def _open(self, document, method):
        """The code step that signs the document with the method once the person enters a good code."""
        step = self.create({"document_model": document._name, "document_id": document.id, "method": method})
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
        if error := self.env[MODEL_PERSON]._current()._signing_try_code(self.code):
            # Shown on the step again rather than raised, so the count of wrong codes is kept.
            self.write({"code": False, "error": error.args[0]})
            return self._action()
        model, method = self.document_model, self.method
        if not model or not method:
            raise UserError(self.env._("This action does not sign."))
        document = dynamic_model(self.env, model).browse(self.document_id)
        if method not in getattr(document, "_signing_methods", ()):
            raise UserError(self.env._("This action does not sign."))
        return getattr(document, method)() or {"type": "ir.actions.act_window_close"}
