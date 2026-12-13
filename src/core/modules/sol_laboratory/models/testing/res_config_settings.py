from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import clean_context

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS, MODEL_ROLE, MODEL_TASK_TYPE
from odoo.addons.sol_laboratory.constants.settings import (
    COLLECTION_TRAVEL_PARAMETER,
    DEFAULT_COLLECTION_TRAVEL_MINUTES,
    DEFAULT_REMINDER_LEAD_MINUTES,
    DEFAULT_REPORT_DELIVERY_LATE_DAYS,
    DEFAULT_SAFETY_MARGIN_DAYS,
    DEFAULT_SAMPLE_RETENTION_REMINDER_DAYS,
    DEFAULT_URGENCY_HOURS,
    REMINDER_LEAD_PARAMETER,
    REPORT_DELIVERY_LATE_PARAMETER,
    SAFETY_MARGIN_PARAMETER,
    SAMPLE_DELIVERY_ROLE_PARAMETER,
    SAMPLE_RETENTION_REMINDER_PARAMETER,
    URGENCY_HOURS_PARAMETER,
)
from odoo.addons.sol_laboratory.services.type_values import value_as

if TYPE_CHECKING:
    from medilab_model_types import Model_res_config_settings as ResConfigSettingsBase
else:
    ResConfigSettingsBase = object


# Cài Đặt
class ResConfigSettings(models.TransientModel, ResConfigSettingsBase):
    _inherit = MODEL_RES_CONFIG_SETTINGS

    @api.model
    def _get_parameter(self, field_name):
        # sudo: only administrators may read system parameters, while features read them for everyone.
        field = self._fields[field_name]
        stored = self.env["ir.config_parameter"].sudo().get_str(value_as(getattr(field, "config_parameter", None), str))
        if stored in (False, None, ""):
            default = field.default
            return default(self) if callable(default) else default
        settings = self.with_context(clean_context(self.env.context)).sudo()
        return settings.default_get([field_name])[field_name]

    @api.model
    def _sample_delivery_role(self):
        """The sample delivery staff role named in the settings, or no role."""
        role_id = self._get_parameter("sample_delivery_role_id")
        return self.env[MODEL_ROLE].sudo().browse(role_id if isinstance(role_id, int) else False).exists()

    if not TYPE_CHECKING:
        # Working days a sample test is due before the date promised to the customer, kept for handling incidents.
        safety_margin_days = fields.Integer(
            config_parameter=SAFETY_MARGIN_PARAMETER,
            default=DEFAULT_SAFETY_MARGIN_DAYS,
            help="Working days a sample test is due before the date promised to the customer, kept for handling "
            "incidents. "
            "Applies to sample tests whose due date is worked out from now on.",
        )
        # Minutes before a planned task starts that its reminder is sent.
        reminder_lead_minutes = fields.Integer(
            string="Reminder lead (minutes)",
            config_parameter=REMINDER_LEAD_PARAMETER,
            default=DEFAULT_REMINDER_LEAD_MINUTES,
        )
        # Days before a sample's retention ends when testers are reminded to dispose of it.
        sample_retention_reminder_days = fields.Integer(
            string="Retention Reminder Days",
            config_parameter=SAMPLE_RETENTION_REMINDER_PARAMETER,
            default=DEFAULT_SAMPLE_RETENTION_REMINDER_DAYS,
            help="Days before a sample's retention ends when testers are reminded to dispose of it.",
        )
        # The role whose people carry dispatches to subcontractors.
        sample_delivery_role_id = fields.Many2one(
            MODEL_ROLE,
            string="Sample Delivery Staff Role",
            config_parameter=SAMPLE_DELIVERY_ROLE_PARAMETER,
            help="Only people holding this role can carry a dispatch to a subcontractor. Carry and sample reception "
            "tasks go to this role unless the administrator routed their task type elsewhere.",
        )
        # Hours before its due date when a sample test becomes urgent and is scheduled before the others.
        urgency_hours = fields.Integer(
            string="Urgency (hours)",
            config_parameter=URGENCY_HOURS_PARAMETER,
            default=DEFAULT_URGENCY_HOURS,
            help="A sample test due within this many hours is urgent: it gets the next free slot on a machine first.",
        )
        # Minutes kept free between two sample collections of one staff member for the travel between them.
        collection_travel_minutes = fields.Integer(
            string="Collection Travel Buffer (minutes)",
            config_parameter=COLLECTION_TRAVEL_PARAMETER,
            default=DEFAULT_COLLECTION_TRAVEL_MINUTES,
            help="Sample delivery staff cannot take two collections whose appointments are closer than this.",
        )
        # Days an issued report may wait for its delivery before it is flagged late.
        report_delivery_late_days = fields.Integer(
            string="Report Delivery Late After (days)",
            config_parameter=REPORT_DELIVERY_LATE_PARAMETER,
            default=DEFAULT_REPORT_DELIVERY_LATE_DAYS,
            help="An issued report not yet sent to the customer after this many days is flagged late.",
        )

    def set_values(self):
        previous = self._sample_delivery_role()
        super().set_values()
        if self.sample_delivery_role_id != previous:
            self.env[MODEL_TASK_TYPE]._route_to_sample_delivery_role(self.sample_delivery_role_id, previous)
