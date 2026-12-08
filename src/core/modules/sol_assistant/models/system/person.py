from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_person as PersonBase
else:
    PersonBase = object

ADMINISTRATOR = "sol_laboratory.group_role_administrator"


# Nhân Sự
class Person(models.Model, PersonBase):
    _inherit = MODEL_PERSON

    if not TYPE_CHECKING:
        # Whether the person's own daily limit replaces the laboratory's limit per person.
        assistant_own_limit = fields.Boolean(string="Own Assistant Limit", groups=ADMINISTRATOR)
        # The tokens the person may use in a day when they have their own limit; 0 turns it off.
        assistant_daily_tokens = fields.Integer(string="Daily Assistant Tokens", groups=ADMINISTRATOR)
