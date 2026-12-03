from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition

from odoo.addons.sol_laboratory.constants.models import MODEL_DIGITAL_SIGNATURE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.constants.signing import VERIFY_PATH
from odoo.addons.sol_laboratory.services.request_env import request_env


class MedilabVerify(http.Controller):
    """Anyone checks a PDF the laboratory digitally signed, or opens a test report from the QR code it prints, without
    signing in."""

    @http.route(VERIFY_PATH, type="http", auth="public", methods=["GET"], **FRONTEND_PAGE)
    def verify_form(self, **kwargs):
        return request.render("sol_laboratory.verify_page", {"result": None})

    @http.route(VERIFY_PATH, type="http", auth="public", methods=["POST"], **FRONTEND_PAGE)
    def verify_file(self, document=None, **kwargs):
        data = document.read() if document else b""
        result = request_env()[MODEL_DIGITAL_SIGNATURE]._verify_file(data) if data else None
        return request.render("sol_laboratory.verify_page", {"result": result})

    @http.route(f"{VERIFY_PATH}/<string:token>", type="http", auth="public", methods=["GET"], **FRONTEND_PAGE)
    def verify_report(self, token, **kwargs):
        values = request_env()[MODEL_TEST_REPORT]._by_verification_token(token)._verification_values()
        # An unknown address answers as a missing page, telling nothing about any report.
        return request.render("sol_laboratory.verify_report_page", values, status=200 if values["found"] else 404)

    @http.route(f"{VERIFY_PATH}/<string:token>/pdf", type="http", auth="public", methods=["GET"])
    def verify_report_pdf(self, token, download=None, **kwargs):
        stored = request_env()[MODEL_TEST_REPORT]._by_verification_token(token)._verification_pdf()
        if stored is None:
            raise request.not_found()
        pdf, filename = stored
        return request.make_response(
            pdf,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", content_disposition(filename, "attachment" if download else "inline")),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
