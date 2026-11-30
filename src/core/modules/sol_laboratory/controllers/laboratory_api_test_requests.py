from odoo import http

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.mobile_documents import readable


class LaboratoryApiTestRequests(http.Controller):
    """Test requests on Medilab Mobile: read-only details with samples, tests and reports, read with the person's
    rights."""

    @laboratory_api_route("/test-requests/<int:request_id>", ["GET"], "getTestRequest", permission=False)
    def get_test_request(self, device, _body, request_id):
        return readable(device.env[MODEL_TEST_REQUEST].browse(request_id))._mobile_detail()
