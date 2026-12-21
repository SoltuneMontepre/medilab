from odoo import http

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route


class LaboratoryApiReportDeliveries(http.Controller):
    """The delivery of an issued test report to the customer on Medilab Mobile: reading it, starting it as Sales do,
    recording it as sample delivery staff do and revoking one recorded by mistake."""

    @laboratory_api_route("/test-reports/<int:report_id>/delivery", ["GET"], "getReportDelivery", permission=False)
    def get_delivery(self, device, _body, report_id):
        return device.env[MODEL_TEST_REPORT]._mobile_delivery_report(report_id)._mobile_delivery()

    @laboratory_api_route(
        "/test-reports/<int:report_id>/delivery/start", ["GET"], "getReportDeliveryStartForm", permission=False
    )
    def get_start_form(self, device, _body, report_id):
        return device.env[MODEL_TEST_REPORT]._mobile_delivery_report(report_id)._mobile_delivery_start_form()

    @laboratory_api_route(
        "/test-reports/<int:report_id>/delivery/start", ["POST"], "startReportDelivery", permission=False
    )
    def start_delivery(self, device, body, report_id):
        report = device.env[MODEL_TEST_REPORT]._mobile_delivery_report(report_id)
        report._start_delivery_from_phone(body)
        return report._mobile_delivery()

    @laboratory_api_route(
        "/test-reports/<int:report_id>/delivery/record", ["POST"], "recordReportDelivery", permission=False
    )
    def record_delivery(self, device, body, report_id):
        report = device.env[MODEL_TEST_REPORT]._mobile_delivery_report(report_id)
        report._record_delivery_from_phone(body)
        return report._mobile_delivery()

    @laboratory_api_route(
        "/test-reports/<int:report_id>/delivery/revoke", ["POST"], "revokeReportDelivery", permission=False
    )
    def revoke_delivery(self, device, _body, report_id):
        report = device.env[MODEL_TEST_REPORT]._mobile_delivery_report(report_id)
        report.action_revoke_delivery()
        return report._mobile_delivery()
