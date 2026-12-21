from werkzeug.exceptions import NotFound

from odoo import http

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_laboratory.services.pdf_viewer_page import report_title, view_file, view_pdf, viewer_path
from odoo.addons.sol_laboratory.services.request_env import request_env


class PdfViewer(http.Controller):
    @http.route(
        "/medilab/pdf-viewer/reports/<int:report_id>/<int:res_id>",
        type="http",
        auth="user",
        methods=["GET"],
        readonly=False,
    )
    def view_report(self, report_id, res_id, **kwargs):
        """The PDF report of a record the person may read, printed now and shown in the viewer."""
        env = request_env()
        if not env.user._is_internal():
            raise NotFound()
        report = env[MODEL_IR_ACTIONS_REPORT].browse(report_id).exists()
        model = report.model
        if not report or report.report_type != "qweb-pdf" or not model or model not in env:
            raise NotFound()
        record = dynamic_model(env, model).browse(res_id).exists()
        if not record:
            raise NotFound()
        record.check_access("read")
        pdf, _type = report._render_qweb_pdf(report.report_name, record.ids)
        return view_pdf(
            pdf,
            report_title(report, record),
            viewer_path(report, record),
            f"/report/pdf/{report.report_name}/{record.id}",
        )

    @http.route(
        "/medilab/laboratory-files/<int:file_id>/view", type="http", auth="user", methods=["GET"], readonly=False
    )
    def view_file(self, file_id, **kwargs):
        """The current version of a laboratory file the person may read, shown read-only in the viewer."""
        if not request_env().user._is_internal():
            raise NotFound()
        return view_file(file_id)
