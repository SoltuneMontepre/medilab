from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_assistant.constants.assistant import SIGNING_CONTEXT
from odoo.addons.sol_laboratory.constants.models import MODEL_APPROVAL_MIXIN, MODEL_PERSON, MODEL_SIGNING_CONFIRMATION
from odoo.addons.sol_laboratory.services.model_lookup import model_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_signing_confirmation as SigningConfirmationBase
else:
    SigningConfirmationBase = object


# Xác Nhận Ký
class SigningConfirmation(models.TransientModel, SigningConfirmationBase):
    _inherit = MODEL_SIGNING_CONFIRMATION

    if not TYPE_CHECKING:
        # True when the assistant's sign card opened the step inside the person's signing window, so it asks for no
        # code, only the click.
        window_open = fields.Boolean(compute="_compute_window_open")

    @api.depends_context("uid", SIGNING_CONTEXT)
    def _compute_window_open(self):
        person = self.env[MODEL_PERSON]._current()
        is_open = bool(self.env.context.get(SIGNING_CONTEXT) and person and person._signing_window_open())
        for step in self:
            step.window_open = is_open

    def action_confirm(self):
        """Inside the signing window, the step opened by the assistant's sign card signs on the click; the document
        checks the window again as it signs."""
        self.ensure_one()
        if not (self.window_open and self.document_model and self.document_id):
            return super().action_confirm()
        try:
            document = model_as(self.env, self.document_model, self.env[MODEL_APPROVAL_MIXIN]).browse(self.document_id)
        except (KeyError, TypeError):
            raise UserError(self.env._("This action does not sign.")) from None
        return document.action_sign() or {"type": "ir.actions.act_window_close"}
