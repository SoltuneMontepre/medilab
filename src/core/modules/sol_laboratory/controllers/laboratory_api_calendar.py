from odoo import http

from odoo.addons.sol_laboratory.constants.models import MODEL_CALENDAR_EVENT
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route


class LaboratoryApiCalendar(http.Controller):
    """The person's personal calendar on Medilab Mobile: active events they attend in a date range, read-only."""

    @laboratory_api_route("/calendar", ["GET"], "listCalendarEvents", permission=False)
    def list_calendar_events(self, device, _body, start, end):
        return {"events": device.env[MODEL_CALENDAR_EVENT]._mobile_events(start, end)}
