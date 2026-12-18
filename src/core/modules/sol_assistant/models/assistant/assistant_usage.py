from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import SQL

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_USAGE
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_USERS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_usage as AssistantUsageBase
else:
    AssistantUsageBase = object


# Mức Dùng Trợ Lý Trong Ngày
class AssistantUsage(models.Model, AssistantUsageBase):
    _name = MODEL_ASSISTANT_USAGE
    _description = "Assistant Usage"

    _person_day_unique = models.Constraint("UNIQUE(user_id, day)", "A person's use is counted once a day.")

    if not TYPE_CHECKING:
        # The person who used the tokens.
        user_id = fields.Many2one(MODEL_RES_USERS, required=True, readonly=True, ondelete="cascade", index=True)
        # The company's day they were used on.
        day = fields.Date(required=True, readonly=True, index=True)
        # The input and output tokens of the person's messages that day, kept when a conversation is deleted.
        tokens = fields.Integer(readonly=True)
        # The tokens of the day an administrator gave back to the person, which no longer count on their limit.
        granted = fields.Integer(readonly=True)

    @api.model
    def _add(self, user_id, day, tokens):
        """Count tokens a person used on a day, in one statement so two turns at once both count."""
        self.env.cr.execute(
            SQL(
                """
                INSERT INTO medilab_assistant_usage (user_id, day, tokens, create_uid, create_date, write_uid, write_date)
                VALUES (%s, %s, %s, %s, now() at time zone 'UTC', %s, now() at time zone 'UTC')
                ON CONFLICT (user_id, day) DO UPDATE SET tokens = medilab_assistant_usage.tokens + EXCLUDED.tokens
                """,
                user_id,
                day,
                tokens,
                self.env.uid,
                self.env.uid,
            )
        )

    @api.model
    def _grant(self, user_id, day):
        """Give a person back the tokens they used on a day, so their count on their limit starts again; the
        laboratory's count keeps them."""
        self.env.cr.execute(
            SQL(
                "UPDATE medilab_assistant_usage SET granted = tokens WHERE user_id = %s AND day = %s",
                user_id,
                day,
            )
        )

    @api.model
    def _used(self, day, user_id):
        """The tokens counted on a day on one person's limit, less what was given back to them, and on the whole
        laboratory's, summed in one statement."""
        self.env.cr.execute(
            SQL(
                """
                SELECT COALESCE(SUM(tokens - COALESCE(granted, 0)) FILTER (WHERE user_id = %s), 0),
                       COALESCE(SUM(tokens), 0)
                  FROM medilab_assistant_usage
                 WHERE day = %s
                """,
                user_id,
                day,
            )
        )
        person, laboratory = self.env.cr.fetchone() or (0, 0)
        return person, laboratory
