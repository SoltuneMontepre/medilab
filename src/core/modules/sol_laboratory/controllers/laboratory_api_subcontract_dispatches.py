from odoo import http

from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.mobile_documents import readable


class LaboratoryApiSubcontractDispatches(http.Controller):
    """Subcontract dispatches on Medilab Mobile: reading a dispatch, and its sample delivery staff handing it over or
    recording that its delivery failed."""

    @laboratory_api_route(
        "/subcontract-dispatches/<int:dispatch_id>", ["GET"], "getSubcontractDispatch", permission=False
    )
    def get_dispatch(self, device, _body, dispatch_id):
        return readable(device.env[MODEL_SUBCONTRACT_DISPATCH].browse(dispatch_id))._mobile_detail()

    @laboratory_api_route(
        "/subcontract-dispatches/<int:dispatch_id>/hand-over", ["POST"], "handOverSubcontractDispatch", permission=False
    )
    def hand_over(self, device, body, dispatch_id):
        dispatch = readable(device.env[MODEL_SUBCONTRACT_DISPATCH].browse(dispatch_id))
        dispatch._hand_over_from_phone(body)
        return dispatch._mobile_detail()

    @laboratory_api_route(
        "/subcontract-dispatches/<int:dispatch_id>/delivery-failed",
        ["POST"],
        "recordSubcontractDispatchFailure",
        permission=False,
    )
    def delivery_failed(self, device, body, dispatch_id):
        dispatch = readable(device.env[MODEL_SUBCONTRACT_DISPATCH].browse(dispatch_id))
        dispatch._report_failed_delivery_from_phone(body["reason"])
        return dispatch._mobile_detail()
