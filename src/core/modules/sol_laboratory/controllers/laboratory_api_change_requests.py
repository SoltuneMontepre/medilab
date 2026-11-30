from odoo import http

from odoo.addons.sol_laboratory.constants.medilab_mobile import CHANGE_REQUEST_PAGE_SIZE
from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.mobile_documents import readable


class LaboratoryApiChangeRequests(http.Controller):
    """Change requests on Medilab Mobile: the requests waiting for the person's approval, reading one, approving it
    with confirmation, and rejecting it with a reason."""

    @laboratory_api_route("/change-requests", ["GET"], "listChangeRequests", permission=False)
    def list_change_requests(self, device, _body, after=None, limit=None, **_awaiting):
        # The list is given by awaiting=me, the only list the route takes.
        page_size = int(limit or CHANGE_REQUEST_PAGE_SIZE)
        offset = int(after or 0)
        requests, more = device.env[MODEL_CHANGE_REQUEST]._mobile_awaiting(offset, page_size)
        return {"change_requests": requests._mobile_values(), "next_after": offset + page_size if more else None}

    @laboratory_api_route("/change-requests/<int:request_id>", ["GET"], "getChangeRequest", permission=False)
    def get_change_request(self, device, _body, request_id):
        return readable(device.env[MODEL_CHANGE_REQUEST].browse(request_id))._mobile_detail()

    @laboratory_api_route("/change-requests/<int:request_id>/sign", ["POST"], "signChangeRequest", permission=False)
    def sign_change_request(self, device, _body, request_id):
        change = readable(device.env[MODEL_CHANGE_REQUEST].browse(request_id))
        change._sign_from_phone()
        return change._mobile_detail()

    @laboratory_api_route("/change-requests/<int:request_id>/reject", ["POST"], "rejectChangeRequest", permission=False)
    def reject_change_request(self, device, body, request_id):
        change = readable(device.env[MODEL_CHANGE_REQUEST].browse(request_id))
        change._reject_from_phone(body["reason"])
        return change._mobile_detail()
