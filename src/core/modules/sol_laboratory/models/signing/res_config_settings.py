from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS
from odoo.addons.sol_laboratory.constants.settings import (
    DEFAULT_SIGNING_CERTIFICATE_ALERT_DAYS,
    DEFAULT_SIGNING_CONFIRMATION_HOURS,
    DIGITAL_SIGNING_PARAMETER,
    SIGNING_CERTIFICATE_ALERT_PARAMETER,
    SIGNING_CONFIRMATION_LIMITS,
    SIGNING_CONFIRMATION_PARAMETER,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_res_config_settings as ResConfigSettingsBase
else:
    ResConfigSettingsBase = object


# Cài Đặt
class ResConfigSettings(models.TransientModel, ResConfigSettingsBase):
    _inherit = MODEL_RES_CONFIG_SETTINGS

    if not TYPE_CHECKING:
        # Whether fully signed documents print as the PDF Viettel Sign signed.
        digital_signing_enabled = fields.Boolean(
            string="Digital Signing",
            config_parameter=DIGITAL_SIGNING_PARAMETER,
            help="Fully signed documents print as the PDF Viettel Sign signed with the laboratory's certificate. "
            "The Viettel Sign account comes from the server's environment.",
        )
        # Days before the laboratory's certificate expires when administrators are alerted.
        signing_certificate_alert_days = fields.Integer(
            string="Certificate Alert (days)",
            config_parameter=SIGNING_CERTIFICATE_ALERT_PARAMETER,
            default=DEFAULT_SIGNING_CERTIFICATE_ALERT_DAYS,
            help="Days before the laboratory's certificate expires when administrators are alerted.",
        )
        # Hours a good signing code lets the person sign again without another code, in a browser or on a phone.
        signing_confirmation_hours = fields.Integer(
            string="Signing Confirmation (hours)",
            config_parameter=SIGNING_CONFIRMATION_PARAMETER,
            default=DEFAULT_SIGNING_CONFIRMATION_HOURS,
            help="After a good code of their signing authenticator, at web login or when signing, a person signs "
            "again in the same browser or on the same phone without another code for this many hours.",
        )

    @api.constrains("signing_confirmation_hours")
    def _check_signing_confirmation_hours(self):
        low, high = SIGNING_CONFIRMATION_LIMITS
        if any(not low <= settings.signing_confirmation_hours <= high for settings in self):
            raise ValidationError(
                self.env._("The signing confirmation lasts from %(low)s to %(high)s hours.", low=low, high=high)
            )
