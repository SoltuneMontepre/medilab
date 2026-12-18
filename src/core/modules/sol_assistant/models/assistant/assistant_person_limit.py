from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_PERSON_LIMIT
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_person_limit as AssistantPersonLimitBase
else:
    AssistantPersonLimitBase = object


# Giới Hạn Trợ Lý Của Nhân Sự
class AssistantPersonLimit(models.Model, AssistantPersonLimitBase):
    _name = MODEL_ASSISTANT_PERSON_LIMIT
    _description = "Assistant Person Limit"
    _rec_name = "person_id"

    _person_unique = models.Constraint("UNIQUE(person_id)", "A person has one daily limit of the assistant.")

    if not TYPE_CHECKING:
        # The person whose daily limit it is.
        person_id = fields.Many2one(MODEL_PERSON, string="Person", required=True, ondelete="cascade")
        # Whether the person's own daily limit replaces the laboratory's limit per person.
        own_limit = fields.Boolean(string="Own Assistant Limit")
        # The tokens the person may use in a day when they have their own limit; 0 turns it off.
        daily_tokens = fields.Integer(string="Daily Assistant Tokens")
