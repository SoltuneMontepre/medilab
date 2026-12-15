from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_assistant.constants.guide import PROFILES
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ROLE_PROFILE
from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_role_profile as AssistantRoleProfileBase
else:
    AssistantRoleProfileBase = object


# Hồ Sơ Trợ Lý Của Vai Trò
class AssistantRoleProfile(models.Model, AssistantRoleProfileBase):
    _name = MODEL_ASSISTANT_ROLE_PROFILE
    _description = "Assistant Role Profile"
    _rec_name = "role_id"

    _role_unique = models.Constraint("UNIQUE(role_id)", "A role has one assistant profile.")

    if not TYPE_CHECKING:
        # The role whose profile it is.
        role_id = fields.Many2one(MODEL_ROLE, string="Role", required=True, ondelete="cascade")
        # The assistant profile of the people with the role, set by the administrator; empty, it is found from the
        # role's permissions.
        profile = fields.Selection(PROFILES, string="Assistant Profile")
