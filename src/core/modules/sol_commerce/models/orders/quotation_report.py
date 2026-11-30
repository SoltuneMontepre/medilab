from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.xml_ids import QUOTATION_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_configured

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_report as IrActionsReportBase
else:
    IrActionsReportBase = object


# Báo Cáo In: on an installation with ONLYOFFICE, a quotation prints from the laboratory's quotation template.
class QuotationReport(models.Model, IrActionsReportBase):
    _inherit = MODEL_IR_ACTIONS_REPORT

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        order, version = self._templated_quotation(report_ref, res_ids)
        if not version:
            return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        order.check_access("read")
        return order._quotation_pdf(version), "pdf"

    def _templated_quotation(self, report_ref, res_ids):
        """The order printed as a quotation and the template version it prints from; no version when the report is
        another one, ONLYOFFICE is not installed or the laboratory has no available quotation template."""
        nothing = self.env[MODEL_SALE_ORDER], None
        if not res_ids or not is_editing_service_configured():
            return nothing
        if self._get_report(report_ref) != self.env.ref(QUOTATION_REPORT, raise_if_not_found=False):
            return nothing
        orders = self.env[MODEL_SALE_ORDER].browse([res_ids] if isinstance(res_ids, int) else res_ids)
        versions = [order._quotation_template_version() for order in orders]
        if not all(versions):
            return nothing
        if len(orders) > 1:
            raise UserError(self.env._("Print quotations one at a time."))
        return orders, versions[0]
