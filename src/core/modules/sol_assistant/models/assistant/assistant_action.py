from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_assistant.constants.assistant import ORIGIN_PHONE, ORIGIN_WEB
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION, MODEL_ASSISTANT_CONVERSATION
from odoo.addons.sol_assistant.models.assistant.assistant_conversation import MODES
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_MIXIN, MODEL_PERMISSION_MIXIN, MODEL_RES_USERS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_action as AssistantActionBase
else:
    AssistantActionBase = object


# Thao Tác Của Trợ Lý
class AssistantAction(models.Model, AssistantActionBase):
    _name = MODEL_ASSISTANT_ACTION
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Assistant Action"
    _order = "id desc"
    _rec_name = "operation"
    _permission_actions = ("read",)

    _key_unique = models.Constraint("UNIQUE(key)", "A call of the model makes one action.")

    if not TYPE_CHECKING:
        # The conversation it was asked in; it stays when the conversation is removed.
        conversation_id = fields.Many2one(MODEL_ASSISTANT_CONVERSATION, readonly=True, ondelete="set null", index=True)
        # The person who asked for it.
        user_id = fields.Many2one(
            MODEL_RES_USERS, string="Person", required=True, readonly=True, ondelete="restrict", index=True
        )
        # The name of the operation that would run, such as task.assign.
        operation = fields.Char(required=True, readonly=True)
        # The arguments it would run with, exactly.
        arguments = fields.Json(readonly=True)
        # The SHA-256 of the arguments as JSON.
        arguments_hash = fields.Char(string="Arguments SHA-256", readonly=True)
        # The change as it was shown to the person.
        summary = fields.Json(readonly=True)
        # The positions, from 0, of the summary's warnings the person ticked before Do it.
        acknowledged = fields.Json(readonly=True)
        # The records it created or changed, as model and id pairs, once it is done; its card shows them as chips.
        documents = fields.Json(readonly=True)
        # The mode it was asked in.
        mode = fields.Selection(MODES, required=True, readonly=True)
        # The web or the phone.
        origin = fields.Selection(
            [(ORIGIN_WEB, "Web"), (ORIGIN_PHONE, "Phone")], required=True, readonly=True, default=ORIGIN_WEB
        )
        # The first action of the plan it belongs to, whose card shows every action of the plan; empty for an action
        # on its own and for a plan's first.
        plan_id = fields.Many2one(MODEL_ASSISTANT_ACTION, string="Plan", readonly=True, ondelete="cascade", index=True)
        # Its place in its plan, from 0 for the first; the plan's actions run in this order.
        plan_index = fields.Integer(readonly=True)
        # proposed, waiting, done, refused, failed, cancelled, signing, or skipped after an earlier action of its plan
        # was not made.
        state = fields.Selection(
            [
                ("proposed", "Proposed"),
                ("waiting", "Waiting"),
                ("done", "Done"),
                ("refused", "Refused"),
                ("failed", "Failed"),
                ("cancelled", "Cancelled"),
                ("signing", "Signing"),
                ("skipped", "Skipped"),
            ],
            string="Status",
            required=True,
            readonly=True,
            default="proposed",
            index=True,
        )
        # What the handler returned, or the refusal the model is told and the message the person is shown.
        result = fields.Json(readonly=True)
        # The sentence the system said once it was done, worded from the result read back in the person's language.
        confirmation = fields.Text(readonly=True)
        # The id of the model's call that asked for it.
        key = fields.Char(required=True, readonly=True)
