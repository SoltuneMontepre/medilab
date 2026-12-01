from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_CALENDAR_ATTENDEE

if TYPE_CHECKING:
    from medilab_model_types import Model_calendar_attendee as CalendarAttendeeBase
else:
    CalendarAttendeeBase = object


# Người Tham Dự
class CalendarAttendee(models.Model, CalendarAttendeeBase):
    _inherit = MODEL_CALENDAR_ATTENDEE

    def _notify_attendees(self, mail_template, notify_author=False, force_send=False, completion_log_message=False):
        # A planned task, a machine booking and a location booking have notifications and reminders of their own, so
        # Odoo's invitation and change emails go only to the attendees of meetings people make.
        meetings = self.filtered(lambda attendee: not attendee.event_id._is_laboratory_booking())
        return super(CalendarAttendee, meetings)._notify_attendees(
            mail_template,
            notify_author=notify_author,
            force_send=force_send,
            completion_log_message=completion_log_message,
        )
