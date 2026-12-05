from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS
from odoo.addons.sol_onboarding.constants.onboarding import AI_KEY_PARAMETER

if TYPE_CHECKING:
    from medilab_model_types import Model_res_config_settings as ResConfigSettingsBase
else:
    ResConfigSettingsBase = object


# Cài Đặt
class ResConfigSettings(models.TransientModel, ResConfigSettingsBase):
    _inherit = MODEL_RES_CONFIG_SETTINGS

    if not TYPE_CHECKING:
        # Key of the Anthropic account that refines the parameters suggested for scope lines; none turns the AI off.
        onboarding_ai_api_key = fields.Char(
            string="Anthropic API Key",
            config_parameter=AI_KEY_PARAMETER,
            help="Collection runs send the rows of a list of accredited tests to Claude, which refines the parameters "
            "the rules suggest for them. Leave it empty to use the rules only.",
        )
