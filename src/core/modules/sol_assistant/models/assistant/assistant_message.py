from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_assistant.constants.assistant import ROLE_ASSISTANT, ROLE_OPERATION, ROLE_PERSON
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ATTACHMENT,
    MODEL_LABORATORY_DEVICE,
    MODEL_LABORATORY_IDEMPOTENCY_MIXIN,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_message as AssistantMessageBase
else:
    AssistantMessageBase = object


# Tin Nhắn Của Cuộc Trò Chuyện: a message the phone sends is kept once per Idempotency-Key.
class AssistantMessage(models.Model, AssistantMessageBase):
    _name = MODEL_ASSISTANT_MESSAGE
    _inherit = [MODEL_LABORATORY_IDEMPOTENCY_MIXIN]
    _description = "Assistant Message"
    _order = "id"
    _idempotency_device_field = "sent_by_device_id"

    if not TYPE_CHECKING:
        # The conversation the message belongs to.
        conversation_id = fields.Many2one(
            MODEL_ASSISTANT_CONVERSATION, required=True, readonly=True, ondelete="cascade", index=True
        )
        # Who wrote it: the person, the assistant or the operations it called.
        role = fields.Selection(
            [(ROLE_PERSON, "Person"), (ROLE_ASSISTANT, "Assistant"), (ROLE_OPERATION, "Operation")],
            required=True,
            readonly=True,
        )
        # What the person or the assistant wrote; the history's search looks for words in it.
        text = fields.Text(readonly=True, index="trigram")
        # The images the person added to the message, attached to it.
        image_ids = fields.Many2many(MODEL_IR_ATTACHMENT, string="Images", readonly=True)
        # The documents the person added to the message, attached to it, kept to attach to a record and never given to
        # the model.
        file_ids = fields.Many2many(
            MODEL_IR_ATTACHMENT,
            "medilab_assistant_message_file_rel",
            "message_id",
            "attachment_id",
            string="Files",
            readonly=True,
        )
        # The operations the assistant called in the message, each as its call's id, the operation's name and the
        # arguments.
        calls = fields.Json(readonly=True)
        # The answers of the operations to those calls, each as the call's id, the operation's name, its data with the
        # records it is about as model and id pairs, or why it was refused.
        answers = fields.Json(readonly=True)
        # The records the person's message names, such as the suggestion they chose, each as its model and id.
        references = fields.Json(readonly=True)
        # The change the person made with Do it, for their message without text that goes on with the turn after it.
        action_id = fields.Many2one(MODEL_ASSISTANT_ACTION, readonly=True, ondelete="set null")
        # The tokens Bedrock read to write the message, with those it read from or wrote to its prompt cache.
        input_tokens = fields.Integer(readonly=True)
        # The tokens Bedrock wrote in the message.
        output_tokens = fields.Integer(readonly=True)
        # The phone the person sent the message from; empty for one sent on the web.
        sent_by_device_id = fields.Many2one(MODEL_LABORATORY_DEVICE, readonly=True, copy=False, ondelete="set null")

    _device_idempotency_key_unique = models.UniqueIndex(
        "(sent_by_device_id, idempotency_key) WHERE idempotency_key IS NOT NULL",
        "This phone already sent a message with this Idempotency-Key.",
    )

    def _answer_list(self):
        """The answers of the message's calls, or an empty list when it has none."""
        self.ensure_one()
        return self.answers if isinstance(self.answers, list) else []
