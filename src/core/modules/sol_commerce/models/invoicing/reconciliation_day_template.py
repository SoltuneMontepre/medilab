from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_RECONCILIATION_DAY,
    RECONCILIATION_BLOCK_BINDINGS,
    RECONCILIATION_REQUIRED_BINDINGS,
    RECONCILIATION_SCALAR_BINDINGS,
    RECONCILIATION_TOTAL_BINDINGS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_RECONCILIATION_DAY
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_report_template as ReportTemplateBase
else:
    ReportTemplateBase = object


def _remove_reconciliation_templates(templates):
    """Without E-commerce nothing prints a reconciliation day, so its templates go with the document type."""
    templates = templates.sudo().with_context(active_test=False)
    templates.version_ids.unlink()
    templates.unlink()


# Mẫu Biểu Mẫu: a template may print reconciliation days.
class ReconciliationDayTemplate(models.Model, ReportTemplateBase):
    _inherit = MODEL_REPORT_TEMPLATE

    if not TYPE_CHECKING:
        document_type = fields.Selection(
            selection_add=[(DOCUMENT_RECONCILIATION_DAY, "Reconciliation Day")],
            ondelete={DOCUMENT_RECONCILIATION_DAY: _remove_reconciliation_templates},
        )

    def _bindings(self):
        if self.document_type != DOCUMENT_RECONCILIATION_DAY:
            return super()._bindings()
        return {
            "scalar": tuple(RECONCILIATION_SCALAR_BINDINGS),
            "block": tuple(RECONCILIATION_BLOCK_BINDINGS),
            "required": RECONCILIATION_REQUIRED_BINDINGS,
        }

    def _example_binding_values(self):
        if self.document_type != DOCUMENT_RECONCILIATION_DAY:
            return super()._example_binding_values()
        return self.env[MODEL_RECONCILIATION_DAY]._example_template_values(PRINT_LANGS[self.language or ""])

    def _starter(self):
        """A reconciliation day template starts with the laboratory's letterhead, the title over the day, the day's
        status, the transactions and the totals."""
        if self.document_type != DOCUMENT_RECONCILIATION_DAY:
            return super()._starter()
        langs = PRINT_LANGS[self.language or ""]
        labels = self.env[MODEL_RECONCILIATION_DAY]._template_labels_in(langs)
        reports = self.env[MODEL_TEST_REPORT]
        names = {**RECONCILIATION_SCALAR_BINDINGS, **RECONCILIATION_BLOCK_BINDINGS}
        number, *scalars = [
            (name, labels[names[name]])
            for name in RECONCILIATION_SCALAR_BINDINGS
            if name not in RECONCILIATION_TOTAL_BINDINGS
        ]
        return report_docx.starter(
            labels["title"],
            reports._letterhead(reports._labels_in(langs)),
            number,
            scalars,
            [
                *(("block", name, labels[key]) for name, key in RECONCILIATION_BLOCK_BINDINGS.items()),
                *(("line", name, labels[names[name]]) for name in RECONCILIATION_TOTAL_BINDINGS),
            ],
        )
