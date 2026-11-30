from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from odoo import api, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST
from odoo.addons.sol_laboratory.constants.medilab_mobile import CALENDAR_MAX_DAYS
from odoo.addons.sol_laboratory.constants.models import MODEL_CALENDAR_EVENT
from odoo.addons.sol_laboratory.services.document_code import document_code
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.mobile_documents import document_screen
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model

if TYPE_CHECKING:
    from medilab_model_types import Model_calendar_event as CalendarEventMobileBase
else:
    CalendarEventMobileBase = object


# Lịch: the active calendar events the person attends, read-only for Medilab Mobile.
class CalendarEventMobile(models.Model, CalendarEventMobileBase):
    _name = MODEL_CALENDAR_EVENT
    _inherit = MODEL_CALENDAR_EVENT

    @api.model
    def _mobile_events(self, start, end):
        """The active events the current user's partner attends that overlap [start, end), ordered by start time."""
        start_dt = _utc_bound(self.env, start, "start")
        end_dt = _utc_bound(self.env, end, "end")
        if end_dt <= start_dt or end_dt - start_dt > timedelta(days=CALENDAR_MAX_DAYS):
            raise LaboratoryFileError(
                INVALID_REQUEST,
                self.env._("The calendar range must end after it starts and span at most %s days.", CALENDAR_MAX_DAYS),
            )
        partner = self.env.user.partner_id
        events = self.search(
            Domain("active", "=", True)
            & Domain("partner_ids", "in", [partner.id])
            & Domain("stop", ">", start_dt)
            & Domain("start", "<", end_dt),
            order="start, id",
        )
        return [event._mobile_event_values() for event in events]

    def _mobile_event_values(self):
        self.ensure_one()
        kind, target = self._mobile_kind_and_target()
        return {
            "id": self.id,
            "name": self.name or "",
            "start": api_datetime(self.start) or "",
            "stop": api_datetime(self.stop) or "",
            "allday": bool(self.allday),
            "location": self.location or self.sudo().location_id.display_name or "",
            "kind": kind,
            "document": self._mobile_document(target),
        }

    def _mobile_kind_and_target(self):
        linked = self.sudo()
        if linked.medilab_task_id:
            return "task", linked.medilab_task_id
        if linked.medilab_booking_ids:
            bookings = linked.medilab_booking_ids.sorted("id")
            own = bookings.filtered(lambda booking: booking.person_id.user_id == self.env.user)
            return "machine_booking", (own or bookings)[0].sample_test_id
        if linked.location_id:
            if linked.machine_booking_id:
                return "location_booking", linked.machine_booking_id.sample_test_id
            return "location_booking", self._mobile_res_target(linked)
        return "event", self._mobile_res_target(linked)

    def _mobile_res_target(self, linked):
        model_name = linked.res_model
        if not model_name or not linked.res_id or model_name == MODEL_CALENDAR_EVENT or model_name not in self.env:
            return None
        return dynamic_model(self.env, model_name).browse(linked.res_id)

    def _mobile_document(self, record):
        if not record:
            return None
        readable = record.exists().with_env(self.env)._filtered_access("read")
        if not readable:
            return None
        return {
            "model": readable._name,
            "id": readable.id,
            "code": document_code(readable),
            "screen": document_screen(readable),
        }


def _utc_bound(env, value, name):
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as error:
        raise LaboratoryFileError(
            INVALID_REQUEST, env._("The parameter %s must be an ISO 8601 date and time.", name)
        ) from error
    if moment.tzinfo:
        moment = moment.astimezone(UTC).replace(tzinfo=None)
    return moment.replace(microsecond=0)
