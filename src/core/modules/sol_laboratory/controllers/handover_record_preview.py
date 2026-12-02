from odoo import http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD
from odoo.addons.sol_laboratory.services.request_env import request_env


class MedilabHandoverRecordPreview(http.Controller):
    """The draft handover record as the PDF that will be issued, which the web's signing screen shows the customer."""

    @http.route(
        "/medilab/handover-records/<int:record_id>/preview/<string:token>", type="http", auth="user", methods=["GET"]
    )
    def preview(self, record_id, token, **kwargs):
        record = request_env()[MODEL_HANDOVER_RECORD].browse(record_id)
        try:
            pdf = record._preview_pdf(token or "")
        except (AccessError, MissingError, UserError):
            return request.not_found()
        return request.make_response(
            pdf,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Length", str(len(pdf))),
                ("Cache-Control", "no-store"),
            ],
        )
