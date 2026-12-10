from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_PERSON_LIMIT
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_GROUP

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_person as PersonBase
else:
    PersonBase = object

# The fields of the person form kept in the person's limit of the assistant, which the audit trail records.
LIMIT_FIELDS = {"assistant_own_limit", "assistant_daily_tokens"}


# Nhân Sự
class Person(models.Model, PersonBase):
    _inherit = MODEL_PERSON

    if not TYPE_CHECKING:
        # The record of the assistant that keeps the person's own daily limit; at most one.
        assistant_limit_ids = fields.One2many(
            MODEL_ASSISTANT_PERSON_LIMIT, "person_id", string="Assistant Person Limit", groups=ADMINISTRATOR_GROUP
        )
        # Whether the person's own daily limit replaces the laboratory's limit per person.
        assistant_own_limit = fields.Boolean(
            string="Own Assistant Limit",
            groups=ADMINISTRATOR_GROUP,
            compute="_compute_assistant_limit",
            inverse="_inverse_assistant_own_limit",
            compute_sudo=True,
            copy=True,
        )
        # The tokens the person may use in a day when they have their own limit; 0 turns it off.
        assistant_daily_tokens = fields.Integer(
            string="Daily Assistant Tokens",
            groups=ADMINISTRATOR_GROUP,
            compute="_compute_assistant_limit",
            inverse="_inverse_assistant_daily_tokens",
            compute_sudo=True,
            copy=True,
        )

    @api.depends("assistant_limit_ids.own_limit", "assistant_limit_ids.daily_tokens")
    def _compute_assistant_limit(self):
        for person in self:
            limit = person.assistant_limit_ids[:1]
            person.assistant_own_limit = limit.own_limit
            person.assistant_daily_tokens = limit.daily_tokens

    def _inverse_assistant_own_limit(self):
        for person in self:
            person._save_assistant_limit({"own_limit": person.assistant_own_limit})

    def _inverse_assistant_daily_tokens(self):
        for person in self:
            person._save_assistant_limit({"daily_tokens": person.assistant_daily_tokens})

    def _save_assistant_limit(self, values):
        """Keep values of the person's daily limit in their limit record, made with the first value set."""
        self.ensure_one()
        # sudo: the limit has no access of its own; the field groups of the person form decide who sets it.
        limit = self.sudo().assistant_limit_ids[:1]
        if limit:
            limit.write(values)
        else:
            self.env[MODEL_ASSISTANT_PERSON_LIMIT].sudo().create({"person_id": self.id, **values})

    @api.model
    def _audit_records_field(self, field):
        return field.name in LIMIT_FIELDS or super()._audit_records_field(field)
