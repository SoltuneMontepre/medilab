from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_PAYMENT_RECEIPT,
    RECEIPT_BLOCK_BINDINGS,
    RECEIPT_REQUIRED_BINDINGS,
    RECEIPT_SCALAR_BINDINGS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_report_template as ReportTemplateBase
else:
    ReportTemplateBase = object


def _remove_receipt_templates(templates):
    """Without E-commerce nothing prints a payment receipt, so its templates go with the document type."""
    templates = templates.sudo().with_context(active_test=False)
    templates.version_ids.unlink()
    templates.unlink()


# Mẫu Biểu Mẫu: a template may print payment receipts.
class PaymentReceiptTemplate(models.Model, ReportTemplateBase):
    _inherit = MODEL_REPORT_TEMPLATE

    if not TYPE_CHECKING:
        document_type = fields.Selection(
            selection_add=[(DOCUMENT_PAYMENT_RECEIPT, "Payment Receipt")],
            ondelete={DOCUMENT_PAYMENT_RECEIPT: _remove_receipt_templates},
        )

    def _bindings(self):
        if self.document_type != DOCUMENT_PAYMENT_RECEIPT:
            return super()._bindings()
        return {
            "scalar": tuple(RECEIPT_SCALAR_BINDINGS),
            "block": tuple(RECEIPT_BLOCK_BINDINGS),
            "required": RECEIPT_REQUIRED_BINDINGS,
        }

    def _example_binding_values(self):
        if self.document_type != DOCUMENT_PAYMENT_RECEIPT:
            return super()._example_binding_values()
        return self.env[MODEL_ACCOUNT_PAYMENT]._example_receipt_values(PRINT_LANGS[self.language or ""])

    def _starter(self):
        """A payment receipt template starts with the laboratory's letterhead, the title over the receipt's number,
        the customer, the day, the method and the amount in a table of labels and values, and the invoices paid."""
        if self.document_type != DOCUMENT_PAYMENT_RECEIPT:
            return super()._starter()
        langs = PRINT_LANGS[self.language or ""]
        labels = self.env[MODEL_ACCOUNT_PAYMENT]._receipt_labels_in(langs)
        reports = self.env[MODEL_TEST_REPORT]
        number, *scalars = [(name, labels[key]) for name, key in RECEIPT_SCALAR_BINDINGS.items()]
        return report_docx.starter(
            labels["title"],
            reports._letterhead(reports._labels_in(langs)),
            number,
            scalars,
            [("block", name, labels[key]) for name, key in RECEIPT_BLOCK_BINDINGS.items()],
        )
