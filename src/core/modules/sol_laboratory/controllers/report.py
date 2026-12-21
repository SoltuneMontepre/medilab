import json

from odoo import http
from odoo.http.stream import content_disposition

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT, MODEL_SAMPLE
from odoo.addons.sol_laboratory.services.request_env import request_env
from odoo.addons.web.controllers.report import ReportController

# The converters that make a file. An HTML report is shown in the browser.
DOWNLOAD_CONVERTERS = ("pdf", "text")
SAMPLE_LABEL_REPORT_NAME = "sol_laboratory.report_sample_label"


def _readonly_unless_downloaded(controller, rule, args):
    # Downloading writes an audit entry, which needs a read/write cursor.
    return args.get("converter") not in DOWNLOAD_CONVERTERS


def _bulk_sample_label_filename(data):
    """Build a meaningful PDF filename when downloading labels for multiple samples."""
    url, type_ = json.loads(data)[:2]
    if not type_.startswith("qweb-pdf") or f"/report/pdf/{SAMPLE_LABEL_REPORT_NAME}/" not in url:
        return None
    report_path = url.split("/report/pdf/", 1)[1].split("?", 1)[0]
    if "/" not in report_path:
        return None
    docids = [int(id_) for id_ in report_path.split("/", 1)[1].split(",") if id_.isdigit()]
    if len(docids) <= 1:
        return None
    samples = request_env()[MODEL_SAMPLE].browse(docids).exists()
    if len(samples) <= 1:
        return None
    requests = samples.mapped("request_id")
    if len(requests) == 1 and requests.code:
        return f"Label {requests.code}.pdf"
    codes = sorted(code for code in samples.mapped("code") if code)
    if len(codes) >= 2:
        return f"Label {codes[0]}-{codes[-1]}.pdf"
    return None


class MedilabReport(ReportController):
    @http.route(readonly=_readonly_unless_downloaded)
    def report_routes(self, reportname, docids=None, converter=None, **data):
        response = super().report_routes(reportname, docids=docids, converter=converter, **data)
        if converter in DOWNLOAD_CONVERTERS and docids:
            report = request_env()[MODEL_IR_ACTIONS_REPORT]._get_report_from_name(reportname)
            report._audit_download([int(id_) for id_ in docids.split(",") if id_.isdigit()])
        return response

    @http.route(["/report/download"], type="http", auth="user")
    def report_download(self, data, context=None, token=None, readonly=True):
        response = super().report_download(data, context=context, token=token, readonly=readonly)
        filename = _bulk_sample_label_filename(data)
        if filename:
            response.headers.set("Content-Disposition", content_disposition(filename))
        return response
