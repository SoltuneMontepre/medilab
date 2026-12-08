from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_assistant.constants.guide import (
    ADMINISTRATOR_ROLE,
    PROFILE_ADMINISTRATOR,
    PROFILE_PERMISSIONS,
    PROFILES,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_role as RoleBase
else:
    RoleBase = object


# Vai Trò
class Role(models.Model, RoleBase):
    _inherit = MODEL_ROLE

    if not TYPE_CHECKING:
        # The assistant profile of the people with the role, which chooses the guide and the areas a conversation
        # starts with; empty, it is found from the role's permissions.
        assistant_profile = fields.Selection(
            PROFILES,
            string="Assistant Profile",
            help="The areas the assistant starts a conversation with for the people with this role. It grants nothing. "
            "Empty, it is found from the role's permissions.",
        )

    def _assistant_profile(self):
        """The role's assistant profile: the one it sets, or the one its permissions give, or none."""
        self.ensure_one()
        if self.assistant_profile:
            return self.assistant_profile
        if self.code == ADMINISTRATOR_ROLE:
            return PROFILE_ADMINISTRATOR
        granted = {(permission.document_model, permission.action) for permission in self.permission_ids}
        actions = {action for _model, action in granted}
        for document_model, action, profile in PROFILE_PERMISSIONS:
            if (document_model, action) in granted or (document_model is None and action in actions):
                return profile
        return False
