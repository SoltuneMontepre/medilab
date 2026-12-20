from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from odoo.addons.sol_assistant.constants.assistant import (
    ACTION_CANCELLED,
    ACTION_SIGNING,
    MODE_ACT,
    MODE_ASK_FIRST,
    MODE_READ_ONLY,
    TITLE_LENGTH,
)
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_USERS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_conversation as AssistantConversationBase
else:
    AssistantConversationBase = object

MODES = [(MODE_READ_ONLY, "Read only"), (MODE_ASK_FIRST, "Ask first"), (MODE_ACT, "Act")]


# Cuộc Trò Chuyện Với Trợ Lý
class AssistantConversation(models.Model, AssistantConversationBase):
    _name = MODEL_ASSISTANT_CONVERSATION
    _description = "Assistant Conversation"
    _order = "last_used_at desc, id desc"
    _rec_name = "title"

    if not TYPE_CHECKING:
        # The person whose conversation it is; nobody else reads it.
        user_id = fields.Many2one(
            MODEL_RES_USERS,
            string="Person",
            required=True,
            readonly=True,
            default=lambda self: self.env.user,
            ondelete="cascade",
            index=True,
        )
        # The start of the first message, until the person renames it.
        title = fields.Char(required=True, default="New conversation")
        # How far the assistant goes: read_only, ask_first or act.
        mode = fields.Selection(MODES, required=True, default=lambda self: self._default_mode())
        # When the person last sent a message in it; the cleanup job removes it a retention period later.
        last_used_at = fields.Datetime(string="Last Used", required=True, default=fields.Datetime.now, index=True)
        # The messages of the person, the assistant and the operations, in order.
        message_ids = fields.One2many(MODEL_ASSISTANT_MESSAGE, "conversation_id", string="Messages")
        # The changes asked in the conversation.
        action_ids = fields.One2many(MODEL_ASSISTANT_ACTION, "conversation_id", string="Actions")
        # The ids of the guide's categories the conversation is given, oldest first; a turn only adds to them, unless
        # their parts are over the guide's budget.
        guide_categories = fields.Json(readonly=True, copy=False)
        # Whether the person stopped the answer being written; the turn ends at its next check and the next turn clears it.
        stop_requested = fields.Boolean(readonly=True, copy=False)

    @api.model
    def _default_mode(self):
        """The mode of the person's last conversation, Ask first for their first."""
        last = self.search([("user_id", "=", self.env.uid)], limit=1)
        return last.mode if last else MODE_ASK_FIRST

    def write(self, vals):
        if "user_id" in vals and not self.env.su:
            raise AccessError(self.env._("A conversation stays with the person who started it."))
        return super().write(vals)

    def unlink(self):
        # The database removes the messages with their conversation, so their images and documents are removed here.
        # sudo: the files are attached to messages, which only the turn writes.
        messages = self.sudo().message_ids
        (messages.image_ids | messages.file_ids).unlink()
        # sudo: only the assistant writes actions. A document left to sign is no longer waited for.
        self.env[MODEL_ASSISTANT_ACTION].sudo().search(
            [("conversation_id", "in", self.ids), ("state", "=", ACTION_SIGNING)]
        ).write({"state": ACTION_CANCELLED})
        return super().unlink()

    def _title_from(self, text):
        """Name the conversation after the start of its first message, unless the person renamed it."""
        for conversation in self:
            if conversation.message_ids:
                continue
            title = " ".join(text.split())
            conversation.title = title if len(title) <= TITLE_LENGTH else f"{title[: TITLE_LENGTH - 1]}…"

    def _cleanup_domain(self, cutoff):
        """The conversations the cleanup job removes with their messages: last used before the cutoff."""
        return Domain("last_used_at", "<", cutoff)
