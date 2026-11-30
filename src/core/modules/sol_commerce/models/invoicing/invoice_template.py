from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_INVOICE,
    INVOICE_BLOCK_BINDINGS,
    INVOICE_HEADER_BINDINGS,
    INVOICE_REQUIRED_BINDINGS,
    INVOICE_SCALAR_BINDINGS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_MOVE
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_report_template as ReportTemplateBase
else:
    ReportTemplateBase = object


def _remove_invoice_templates(templates):
    """Without E-commerce nothing prints a laboratory invoice, so its templates go with the document type."""
    templates = templates.sudo().with_context(active_test=False)
    templates.version_ids.unlink()
    templates.unlink()


# Mẫu Biểu Mẫu: a template may print invoices.
class InvoiceTemplate(models.Model, ReportTemplateBase):
    _inherit = MODEL_REPORT_TEMPLATE

    if not TYPE_CHECKING:
        document_type = fields.Selection(
            selection_add=[(DOCUMENT_INVOICE, "Invoice")], ondelete={DOCUMENT_INVOICE: _remove_invoice_templates}
        )

    def _bindings(self):
        if self.document_type != DOCUMENT_INVOICE:
            return super()._bindings()
        return {
            "scalar": tuple(INVOICE_SCALAR_BINDINGS),
            "block": tuple(INVOICE_BLOCK_BINDINGS),
            "required": INVOICE_REQUIRED_BINDINGS,
        }

    def _example_binding_values(self):
        if self.document_type != DOCUMENT_INVOICE:
            return super()._example_binding_values()
        return self.env[MODEL_ACCOUNT_MOVE]._example_invoice_values(PRINT_LANGS[self.language or ""])

    def _starter(self):
        """An invoice template starts with the laboratory's letterhead, the title over the invoice's number, its kind,
        its dates and the customer in a table of labels and values, the invoiced lines, the totals with the taxes, the
        amount in words and the payment details."""
        if self.document_type != DOCUMENT_INVOICE:
            return super()._starter()
        langs = PRINT_LANGS[self.language or ""]
        labels = self.env[MODEL_ACCOUNT_MOVE]._invoice_labels_in(langs)
        reports = self.env[MODEL_TEST_REPORT]
        names = {**INVOICE_SCALAR_BINDINGS, **INVOICE_BLOCK_BINDINGS}

        def bound(name):
            return name, labels[names[name]]

        number, *scalars = [bound(name) for name in INVOICE_HEADER_BINDINGS]
        return report_docx.starter(
            labels["title"],
            reports._letterhead(reports._labels_in(langs)),
            number,
            scalars,
            [
                ("block", *bound("lines")),
                ("line", *bound("amount_untaxed")),
                ("plain", *bound("taxes")),
                ("line", *bound("amount_total")),
                ("line", *bound("amount_paid")),
                ("line", *bound("amount_owed")),
                ("line", *bound("amount_in_words")),
                ("block", *bound("payment_details")),
            ],
        )
