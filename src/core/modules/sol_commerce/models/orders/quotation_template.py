from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_QUOTATION,
    QUOTATION_BLOCK_BINDINGS,
    QUOTATION_REQUIRED_BINDINGS,
    QUOTATION_SCALAR_BINDINGS,
    QUOTATION_TOTAL_BINDINGS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_report_template as ReportTemplateBase
else:
    ReportTemplateBase = object


def _remove_quotation_templates(templates):
    """Without E-commerce nothing prints a quotation, so its templates go with the document type."""
    templates = templates.sudo().with_context(active_test=False)
    templates.version_ids.unlink()
    templates.unlink()


# Mẫu Biểu Mẫu: a template may print quotations.
class QuotationTemplate(models.Model, ReportTemplateBase):
    _inherit = MODEL_REPORT_TEMPLATE

    if not TYPE_CHECKING:
        document_type = fields.Selection(
            selection_add=[(DOCUMENT_QUOTATION, "Quotation")], ondelete={DOCUMENT_QUOTATION: _remove_quotation_templates}
        )

    def _bindings(self):
        if self.document_type != DOCUMENT_QUOTATION:
            return super()._bindings()
        return {
            "scalar": tuple(QUOTATION_SCALAR_BINDINGS),
            "block": tuple(QUOTATION_BLOCK_BINDINGS),
            "required": QUOTATION_REQUIRED_BINDINGS,
        }

    def _example_binding_values(self):
        if self.document_type != DOCUMENT_QUOTATION:
            return super()._example_binding_values()
        return self.env[MODEL_SALE_ORDER]._example_quotation_values(PRINT_LANGS[self.language or ""])

    def _starter(self):
        """A quotation template starts with the laboratory's letterhead, the title over the quotation number, the
        customer and the dates, the quoted lines, the totals and the payment details."""
        if self.document_type != DOCUMENT_QUOTATION:
            return super()._starter()
        langs = PRINT_LANGS[self.language or ""]
        labels = self.env[MODEL_SALE_ORDER]._quotation_labels_in(langs)
        report_labels = self.env[MODEL_TEST_REPORT]._labels_in(langs)

        def bound(name):
            return name, labels[{**QUOTATION_SCALAR_BINDINGS, **QUOTATION_BLOCK_BINDINGS}[name]]

        number, *scalars = [bound(name) for name in QUOTATION_SCALAR_BINDINGS if name not in QUOTATION_TOTAL_BINDINGS]
        return report_docx.starter(
            labels["title"],
            self.env[MODEL_TEST_REPORT]._letterhead(report_labels),
            number,
            scalars,
            [
                ("block", *bound("lines")),
                *(("line", *bound(name)) for name in QUOTATION_TOTAL_BINDINGS),
                ("block", *bound("payment_details")),
            ],
        )
