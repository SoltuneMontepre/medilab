from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_assistant.constants.guide import (
    ADMINISTRATOR_ROLE,
    PROFILE_ADMINISTRATOR,
    PROFILE_PERMISSIONS,
    PROFILES,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ROLE_PROFILE
from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_GROUP

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_role as RoleBase
else:
    RoleBase = object

# The field of the role form kept in the role's profile of the assistant, which the audit trail records.
PROFILE_FIELD = "assistant_profile"


# Vai Trò
class Role(models.Model, RoleBase):
    _inherit = MODEL_ROLE

    if not TYPE_CHECKING:
        # The record of the assistant that keeps the role's assistant profile; at most one.
        assistant_profile_ids = fields.One2many(
            MODEL_ASSISTANT_ROLE_PROFILE, "role_id", string="Assistant Role Profile", groups=ADMINISTRATOR_GROUP
        )
        # The assistant profile of the people with the role, which chooses the guide and the areas a conversation
        # starts with; empty, it is found from the role's permissions.
        assistant_profile = fields.Selection(
            PROFILES,
            string="Assistant Profile",
            compute="_compute_assistant_profile",
            inverse="_inverse_assistant_profile",
            compute_sudo=True,
            copy=True,
            help="The areas the assistant starts a conversation with for the people with this role. It grants nothing. "
            "Empty, it is found from the role's permissions.",
        )

    @api.depends("assistant_profile_ids.profile")
    def _compute_assistant_profile(self):
        for role in self:
            role.assistant_profile = role.assistant_profile_ids[:1].profile

    def _inverse_assistant_profile(self):
        for role in self:
            # sudo: the profile has no access of its own; the role form decides who sets it.
            profile = role.sudo().assistant_profile_ids[:1]
            if profile:
                profile.profile = role.assistant_profile
            else:
                self.env[MODEL_ASSISTANT_ROLE_PROFILE].sudo().create(
                    {"role_id": role.id, "profile": role.assistant_profile}
                )

    @api.model
    def _audit_records_field(self, field):
        return field.name == PROFILE_FIELD or super()._audit_records_field(field)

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
