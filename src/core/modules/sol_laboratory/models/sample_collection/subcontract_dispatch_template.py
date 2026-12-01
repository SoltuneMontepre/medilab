from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_REPORT_TEMPLATE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.report_templates import (
    DISPATCH_BLOCK_BINDINGS,
    DISPATCH_REQUIRED_BINDINGS,
    DISPATCH_SCALAR_BINDINGS,
    DOCUMENT_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_report_template as ReportTemplateBase
else:
    ReportTemplateBase = object


# Mẫu Biểu Mẫu: a template may print subcontract dispatches.
class SubcontractDispatchTemplate(models.Model, ReportTemplateBase):
    _inherit = MODEL_REPORT_TEMPLATE

    def _bindings(self):
        if self.document_type != DOCUMENT_SUBCONTRACT_DISPATCH:
            return super()._bindings()
        return {
            "scalar": tuple(DISPATCH_SCALAR_BINDINGS),
            "block": tuple(DISPATCH_BLOCK_BINDINGS),
            "required": DISPATCH_REQUIRED_BINDINGS,
        }

    def _example_binding_values(self):
        if self.document_type != DOCUMENT_SUBCONTRACT_DISPATCH:
            return super()._example_binding_values()
        return self.env[MODEL_SUBCONTRACT_DISPATCH]._example_template_values(PRINT_LANGS[self.language or ""])

    def _starter(self):
        """A subcontract dispatch template starts with the laboratory's letterhead, the title over the dispatch's
        number, the subcontractor, the dates and the carrier in a table of labels and values, and the tests sent."""
        if self.document_type != DOCUMENT_SUBCONTRACT_DISPATCH:
            return super()._starter()
        langs = PRINT_LANGS[self.language or ""]
        labels = self.env[MODEL_SUBCONTRACT_DISPATCH]._template_labels_in(langs)
        reports = self.env[MODEL_TEST_REPORT]
        number, *scalars = [(name, labels[key]) for name, key in DISPATCH_SCALAR_BINDINGS.items()]
        return report_docx.starter(
            labels["title"],
            reports._letterhead(reports._labels_in(langs)),
            number,
            scalars,
            [("block", name, labels[key]) for name, key in DISPATCH_BLOCK_BINDINGS.items()],
            logo=reports._letterhead_logo(),
        )
