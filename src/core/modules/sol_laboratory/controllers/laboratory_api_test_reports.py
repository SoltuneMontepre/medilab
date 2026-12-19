from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition

from odoo.addons.sol_laboratory.constants.medilab_mobile import TEST_REPORT_PAGE_SIZE
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.mobile_documents import readable


class LaboratoryApiTestReports(http.Controller):
    """Test reports on Medilab Mobile: the reports waiting for the person's signature, reading a report and its PDF,
    signing it with confirmation, checking its signing in the VNPT SmartCA app, and rejecting it with a reason and the
    results to check again."""

    @laboratory_api_route("/test-reports", ["GET"], "listTestReports", permission=False)
    def list_test_reports(self, device, _body, after=None, limit=None, **_awaiting):
        # The list is given by awaiting=me, the only list the route takes.
        page_size = int(limit or TEST_REPORT_PAGE_SIZE)
        offset = int(after or 0)
        reports, more = device.env[MODEL_TEST_REPORT]._mobile_awaiting(offset, page_size)
        return {"reports": reports._mobile_values(), "next_after": offset + page_size if more else None}

    @laboratory_api_route("/test-reports/<int:report_id>", ["GET"], "getTestReport", permission=False)
    def get_test_report(self, device, _body, report_id):
        return readable(device.env[MODEL_TEST_REPORT].browse(report_id))._mobile_detail()

    @laboratory_api_route("/test-reports/<int:report_id>/pdf", ["GET"], "downloadTestReportPdf", permission=False)
    def download_pdf(self, device, _body, report_id):
        pdf, filename = readable(device.env[MODEL_TEST_REPORT].browse(report_id))._mobile_pdf()
        return request.make_response(
            pdf,
            headers=[
                ("Content-Type", "application/pdf"),
                ("Content-Disposition", content_disposition(filename)),
                ("Cache-Control", "private, no-store"),
            ],
        )

    @laboratory_api_route("/test-reports/<int:report_id>/sign", ["POST"], "signTestReport", permission=False)
    def sign_test_report(self, device, body, report_id):
        report = readable(device.env[MODEL_TEST_REPORT].browse(report_id))
        report._sign_from_phone(body.get("candidate_id"))
        detail = report._mobile_detail()
        smartca = report._mobile_smartca()
        if smartca:
            detail["smartca"] = smartca
        return detail

    @laboratory_api_route(
        "/test-reports/<int:report_id>/digital-signing", ["POST"], "checkTestReportDigitalSigning", permission=False
    )
    def check_digital_signing(self, device, _body, report_id):
        report = readable(device.env[MODEL_TEST_REPORT].browse(report_id))
        return report._check_digital_signing_from_phone()

    @laboratory_api_route("/test-reports/<int:report_id>/reject", ["POST"], "rejectTestReport", permission=False)
    def reject_test_report(self, device, body, report_id):
        report = readable(device.env[MODEL_TEST_REPORT].browse(report_id))
        report._reject_from_phone(body["reason"], body["result_ids"])
        return report._mobile_detail()
