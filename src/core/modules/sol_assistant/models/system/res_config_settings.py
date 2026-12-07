from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_assistant.constants.guide import DEFAULT_GUIDE_BUDGET, GUIDE_BUDGET_PARAMETER
from odoo.addons.sol_assistant.constants.settings import (
    DEFAULT_LABORATORY_LIMIT,
    DEFAULT_MODEL,
    DEFAULT_PERSON_LIMIT,
    DEFAULT_RETENTION_DAYS,
    DEFAULT_STAGE_MODEL,
    LABORATORY_LIMIT_PARAMETER,
    MODEL_PARAMETER,
    PERSON_LIMIT_PARAMETER,
    RETENTION_PARAMETER,
    UNDERSTAND_MODEL_PARAMETER,
    VERIFY_MODEL_PARAMETER,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS

if TYPE_CHECKING:
    from medilab_model_types import Model_res_config_settings as ResConfigSettingsBase
else:
    ResConfigSettingsBase = object


# Cài Đặt
class ResConfigSettings(models.TransientModel, ResConfigSettingsBase):
    _inherit = MODEL_RES_CONFIG_SETTINGS

    if not TYPE_CHECKING:
        # The Bedrock inference profile the assistant calls.
        assistant_model = fields.Char(
            string="Assistant Model",
            config_parameter=MODEL_PARAMETER,
            default=DEFAULT_MODEL,
            help="The Amazon Bedrock inference profile of the model that answers.",
        )
        # The Bedrock inference profile that reads a message before the assistant answers.
        assistant_understand_model = fields.Char(
            string="Understanding Model",
            config_parameter=UNDERSTAND_MODEL_PARAMETER,
            default=DEFAULT_STAGE_MODEL,
            help="The Amazon Bedrock inference profile of the model that reads a message before the assistant answers.",
        )
        # The Bedrock inference profile that checks a help answer against the guide before it is shown.
        assistant_verify_model = fields.Char(
            string="Reviewer Model",
            config_parameter=VERIFY_MODEL_PARAMETER,
            default=DEFAULT_STAGE_MODEL,
            help="The Amazon Bedrock inference profile of the model that checks a help answer against the guide.",
        )
        # The tokens a person may use in a day, unless their person form sets their own; 0 turns the limit off.
        assistant_daily_tokens_per_person = fields.Integer(
            string="Daily Tokens per Person",
            config_parameter=PERSON_LIMIT_PARAMETER,
            default=DEFAULT_PERSON_LIMIT,
            help="0 turns the limit off. A person form can set a person's own limit.",
        )
        # The tokens the whole laboratory may use in a day; 0 turns the limit off.
        assistant_daily_tokens_laboratory = fields.Integer(
            string="Daily Tokens of the Laboratory",
            config_parameter=LABORATORY_LIMIT_PARAMETER,
            default=DEFAULT_LABORATORY_LIMIT,
            help="0 turns the limit off.",
        )
        # Days a conversation is kept after it was last used.
        assistant_retention_days = fields.Integer(
            string="Keep Conversations (days)",
            config_parameter=RETENTION_PARAMETER,
            default=DEFAULT_RETENTION_DAYS,
        )
        # The tokens of the guide's parts a conversation may be given beyond its core and the role guides.
        assistant_guide_tokens = fields.Integer(
            string="Guide Tokens per Conversation",
            config_parameter=GUIDE_BUDGET_PARAMETER,
            default=DEFAULT_GUIDE_BUDGET,
            help="How much of the application guide a conversation may be given beyond its core and the role guides.",
        )
