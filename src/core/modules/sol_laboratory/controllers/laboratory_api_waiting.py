from odoo import http

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route


class LaboratoryApiWaiting(http.Controller):
    """How many documents wait for the person in each app of Medilab Mobile, for the counts on the app shortcuts."""

    @laboratory_api_route("/waiting", ["GET"], "getWaiting", permission=False)
    def get_waiting(self, device, _body):
        return device.env[MODEL_PERSON]._mobile_waiting()
