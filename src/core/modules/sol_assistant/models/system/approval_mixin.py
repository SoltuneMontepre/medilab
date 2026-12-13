from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_assistant.constants.assistant import SIGNING_CONTEXT
from odoo.addons.sol_assistant.services.parts.signing import SigningInsideTurn, in_assistant_turn
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_MIXIN,
    MODEL_PERSON,
    MODEL_SIGNING_CONFIRMATION,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_approval_mixin as ApprovalMixinBase
else:
    ApprovalMixinBase = object


# Phê duyệt bằng chữ ký
class ApprovalMixin(models.AbstractModel, ApprovalMixinBase):
    """Nothing signs inside a turn of the assistant: only the person signs, in the document's own signing dialog, which
    the assistant's sign card opens also inside their signing window."""

    _inherit = MODEL_APPROVAL_MIXIN

    def _assistant_check_outside_turn(self):
        if in_assistant_turn():
            raise SigningInsideTurn(self.env._("Only the person signs, on the document."))

    def action_sign(self):
        self._assistant_check_outside_turn()
        return super().action_sign()

    def action_request_sign(self):
        self._assistant_check_outside_turn()
        if not self.env.context.get(SIGNING_CONTEXT):
            return super().action_request_sign()
        self.ensure_one()
        self._approval_check_actor()
        self.env[MODEL_PERSON]._current()._signing_check_ready()
        return self.env[MODEL_SIGNING_CONFIRMATION]._open(self)

    def _approval_sign(self):
        self._assistant_check_outside_turn()
        return super()._approval_sign()

    def _approval_record(self, level, decision, reason=False):
        self._assistant_check_outside_turn()
        return super()._approval_record(level, decision, reason)
