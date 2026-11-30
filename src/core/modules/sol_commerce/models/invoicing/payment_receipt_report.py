from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT
from odoo.addons.sol_commerce.constants.xml_ids import PAYMENT_RECEIPT_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_configured

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_report as IrActionsReportBase
else:
    IrActionsReportBase = object


# Báo Cáo In: on an installation with ONLYOFFICE, a payment receipt prints from the laboratory's template.
class PaymentReceiptReport(models.Model, IrActionsReportBase):
    _inherit = MODEL_IR_ACTIONS_REPORT

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        payment = self._templated_payment_receipt(report_ref, res_ids)
        if payment:
            payment.check_access("read")
            pdf = payment._receipt_template_pdf(payment._receipt_template_version())
            if pdf:
                return pdf, "pdf"
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _templated_payment_receipt(self, report_ref, res_ids):
        """The one customer payment printed that has a template to print from; nothing when the report is another one,
        several receipts print together, ONLYOFFICE is not installed or the laboratory has no available template."""
        nothing = self.env[MODEL_ACCOUNT_PAYMENT]
        ids = [res_ids] if isinstance(res_ids, int) else list(res_ids or ())
        if len(ids) != 1 or not is_editing_service_configured():
            return nothing
        if self._get_report(report_ref) != self.env.ref(PAYMENT_RECEIPT_REPORT, raise_if_not_found=False):
            return nothing
        payment = nothing.browse(ids)
        if payment.sudo().partner_type != "customer":
            return nothing
        return payment if payment._receipt_template_version() else nothing
