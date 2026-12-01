from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT, MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.constants.xml_ids import SUBCONTRACT_DISPATCH_REPORT
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_configured

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_report as IrActionsReportBase
else:
    IrActionsReportBase = object


# Báo Cáo In: on an installation with ONLYOFFICE, a subcontract dispatch prints from the laboratory's template.
class SubcontractDispatchReport(models.Model, IrActionsReportBase):
    _inherit = MODEL_IR_ACTIONS_REPORT

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        dispatch = self._templated_subcontract_dispatch(report_ref, res_ids)
        if not dispatch:
            return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        dispatch.check_access("read")
        return dispatch._template_pdf(dispatch._template_version()), "pdf"

    def _templated_subcontract_dispatch(self, report_ref, res_ids):
        """The one dispatch printed that has a template to print from; nothing when the report is another one, several
        dispatches print together, ONLYOFFICE is not installed or the laboratory has no available template."""
        nothing = self.env[MODEL_SUBCONTRACT_DISPATCH]
        ids = [res_ids] if isinstance(res_ids, int) else list(res_ids or ())
        if len(ids) != 1 or not is_editing_service_configured():
            return nothing
        if self._get_report(report_ref) != self.env.ref(SUBCONTRACT_DISPATCH_REPORT, raise_if_not_found=False):
            return nothing
        dispatch = nothing.browse(ids)
        return dispatch if dispatch._template_version() else nothing
