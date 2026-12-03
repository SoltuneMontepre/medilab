from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_CALENDAR_EVENT, MODEL_MAIL_MESSAGE
from odoo.addons.sol_laboratory.constants.scheduling import CALENDAR_SYNC_CONTEXT, CALENDAR_SYNC_TOKEN

if TYPE_CHECKING:
    from medilab_model_types import Model_calendar_event as CalendarEventBase
else:
    CalendarEventBase = object

# The layout Odoo sends a meeting's invitation and change emails in.
ODOO_INVITATION_LAYOUT = "mail.mail_notification_light"


# Lịch
class CalendarEventInvitation(models.Model, CalendarEventBase):
    _inherit = MODEL_CALENDAR_EVENT

    def _is_laboratory_booking(self):
        """True when the event is the slot of a planned task, a machine booking or a location booking."""
        self.ensure_one()
        # A booking's event is linked to it only after it is created, so the event made by a schedule sync counts too.
        synced = self.env.context.get(CALENDAR_SYNC_CONTEXT) is CALENDAR_SYNC_TOKEN
        return synced or bool(
            self.medilab_task_id or self.medilab_booking_ids or self.location_id or self.machine_booking_id
        )

    def _notify_by_email_render_layout(self, message, recipients_group, render_values=None):
        # A meeting's invitation keeps Odoo's text and buttons, in the layout of the laboratory's other emails.
        if message.email_layout_xmlid != ODOO_INVITATION_LAYOUT:
            return super()._notify_by_email_render_layout(message, recipients_group, render_values=render_values)
        lang = (render_values or {}).get("lang") or self.env.lang
        return (
            self.env[MODEL_MAIL_MESSAGE]
            .with_context(lang=lang)
            ._render_notice_email(
                {"title": message.subject or message.record_name or "", "body": message.body, "preferences": False}
            )
        )
