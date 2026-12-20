from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_assistant.constants.assistant import MESSAGE_LENGTH, STARTERS
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_STARTER
from odoo.addons.sol_laboratory.constants.models import MODEL_ARCHIVE_MIXIN, MODEL_AUDIT_MIXIN, MODEL_PERMISSION_MIXIN

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_starter as AssistantStarterBase
else:
    AssistantStarterBase = object


# Gợi Ý Mở Đầu Trợ Lý
class AssistantStarter(models.Model, AssistantStarterBase):
    _name = MODEL_ASSISTANT_STARTER
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_ARCHIVE_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Assistant Starter"
    _order = "sequence, id"
    _permission_actions = ("create", "edit", "archive", "delete")

    if not TYPE_CHECKING:
        # The message a new conversation offers to send, in each language, such as "What are my tasks today?".
        name = fields.Char(string="Message", required=True, translate=True, size=MESSAGE_LENGTH)
        # Its place among the starters a new conversation offers.
        sequence = fields.Integer(default=10)
        # False once archived; an archived starter is no longer offered.
        active = fields.Boolean(default=True)

    @api.model
    def _offered(self):
        """The starters a new conversation offers, in their order and the person's language."""
        return [{"id": starter.id, "text": starter.name} for starter in self.search([], limit=STARTERS)]
