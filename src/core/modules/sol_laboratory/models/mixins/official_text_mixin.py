from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.sol_laboratory.constants.models import MODEL_OFFICIAL_TEXT_MIXIN

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_official_text_mixin as OfficialTextMixinBase
else:
    OfficialTextMixinBase = object


# Links a record to the page where its official text is published, such as a regulation or a testing method.
class OfficialTextMixin(models.AbstractModel, OfficialTextMixinBase):
    _name = MODEL_OFFICIAL_TEXT_MIXIN
    _description = "Official Text"

    if not TYPE_CHECKING:
        # Address of the official text, such as its page in the Official Gazette or the publisher's page of a standard.
        official_url = fields.Char(string="Official Text")

    @api.constrains("official_url")
    def _check_official_url(self):
        for record in self.filtered("official_url"):
            if not (record.official_url or "").startswith(("https://", "http://")):
                raise ValidationError(
                    self.env._(
                        "The official text of %s must be a web address starting with https://.", record.display_name
                    )
                )
