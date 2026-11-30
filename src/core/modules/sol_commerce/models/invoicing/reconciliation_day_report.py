from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_commerce.constants.models import MODEL_RECONCILIATION_DAY
from odoo.addons.sol_commerce.constants.xml_ids import RECONCILIATION_DAY_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_configured

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_report as IrActionsReportBase
else:
    IrActionsReportBase = object


# Báo Cáo In: on an installation with ONLYOFFICE, a reconciliation day prints from the laboratory's template.
class ReconciliationDayReport(models.Model, IrActionsReportBase):
    _inherit = MODEL_IR_ACTIONS_REPORT

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        day = self._templated_reconciliation_day(report_ref, res_ids)
        if not day:
            return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        day.check_access("read")
        return day._template_pdf(day._template_version()), "pdf"

    def _templated_reconciliation_day(self, report_ref, res_ids):
        """The one day printed that has a template to print from; nothing when the report is another one, several days
        print together, ONLYOFFICE is not installed or the laboratory has no available template."""
        nothing = self.env[MODEL_RECONCILIATION_DAY]
        ids = [res_ids] if isinstance(res_ids, int) else list(res_ids or ())
        if len(ids) != 1 or not is_editing_service_configured():
            return nothing
        if self._get_report(report_ref) != self.env.ref(RECONCILIATION_DAY_REPORT, raise_if_not_found=False):
            return nothing
        day = nothing.browse(ids)
        return day if day._template_version() else nothing
