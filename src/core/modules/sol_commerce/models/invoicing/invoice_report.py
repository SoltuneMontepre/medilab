from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_MOVE
from odoo.addons.sol_commerce.constants.xml_ids import INVOICE_REPORTS
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_configured

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_report as IrActionsReportBase
else:
    IrActionsReportBase = object


# Báo Cáo In: on an installation with ONLYOFFICE, a laboratory invoice prints from the laboratory's template.
class InvoiceReport(models.Model, IrActionsReportBase):
    _inherit = MODEL_IR_ACTIONS_REPORT

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        invoice = self._templated_invoice(report_ref, res_ids)
        if invoice:
            invoice.check_access("read")
            pdf = invoice._invoice_template_pdf(invoice._invoice_template_version())
            if pdf:
                return pdf, "pdf"
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _get_rendering_context(self, report, docids, data):
        data = super()._get_rendering_context(report, docids, data)
        # Odoo prints a posted invoice that was never sent through its own sending as pro forma. A posted laboratory
        # invoice is the invoice itself, whether it was emailed or not.
        if data.get("proforma") and report.model == MODEL_ACCOUNT_MOVE:
            invoices = self.env[MODEL_ACCOUNT_MOVE].browse(docids).sudo()
            if invoices and all(invoice._is_issued_laboratory_invoice() for invoice in invoices):
                data["proforma"] = False
        return data

    def _templated_invoice(self, report_ref, res_ids):
        """The one laboratory invoice printed that has a template to print from; nothing when the report is another
        one, several invoices print together, the entry is no laboratory invoice, ONLYOFFICE is not installed or the
        laboratory has no available template."""
        nothing = self.env[MODEL_ACCOUNT_MOVE]
        ids = [res_ids] if isinstance(res_ids, int) else list(res_ids or ())
        if len(ids) != 1 or not is_editing_service_configured():
            return nothing
        reports = [self.env.ref(xml_id, raise_if_not_found=False) for xml_id in INVOICE_REPORTS]
        if self._get_report(report_ref) not in reports:
            return nothing
        invoice = nothing.browse(ids)
        if not invoice.sudo().invoice_kind:
            return nothing
        return invoice if invoice._invoice_template_version() else nothing
