from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_IR_ACTIONS_REPORT
from odoo.addons.sol_laboratory.constants.xml_ids import HANDOVER_RECORD_REPORT
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_configured

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_report as IrActionsReportBase
else:
    IrActionsReportBase = object


# Báo Cáo In: on an installation with ONLYOFFICE, a handover record prints from the laboratory's template.
class HandoverRecordReport(models.Model, IrActionsReportBase):
    _inherit = MODEL_IR_ACTIONS_REPORT

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        record = self._templated_handover_record(report_ref, res_ids)
        if record:
            record.check_access("read")
            pdf = record._template_pdf(record._template_version())
            if pdf:
                return pdf, "pdf"
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _templated_handover_record(self, report_ref, res_ids):
        """The one handover record printed that has a template to print from; nothing when the report is another one,
        several records print together, ONLYOFFICE is not installed or the laboratory has no available template."""
        nothing = self.env[MODEL_HANDOVER_RECORD]
        ids = [res_ids] if isinstance(res_ids, int) else list(res_ids or ())
        if len(ids) != 1 or not is_editing_service_configured():
            return nothing
        if self._get_report(report_ref) != self.env.ref(HANDOVER_RECORD_REPORT, raise_if_not_found=False):
            return nothing
        record = nothing.browse(ids)
        return record if record._template_version() else nothing
