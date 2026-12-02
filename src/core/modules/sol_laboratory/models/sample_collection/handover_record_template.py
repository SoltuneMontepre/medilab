from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_REPORT_TEMPLATE,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.report_templates import (
    DOCUMENT_HANDOVER_RECORD,
    HANDOVER_BLOCK_BINDINGS,
    HANDOVER_REQUIRED_BINDINGS,
    HANDOVER_SCALAR_BINDINGS,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_report_template as ReportTemplateBase
else:
    ReportTemplateBase = object


# Mẫu Biểu Mẫu: a template may print handover records.
class HandoverRecordTemplate(models.Model, ReportTemplateBase):
    _inherit = MODEL_REPORT_TEMPLATE

    def _bindings(self):
        if self.document_type != DOCUMENT_HANDOVER_RECORD:
            return super()._bindings()
        return {
            "scalar": tuple(HANDOVER_SCALAR_BINDINGS),
            "block": tuple(HANDOVER_BLOCK_BINDINGS),
            "required": HANDOVER_REQUIRED_BINDINGS,
        }

    def _example_binding_values(self):
        if self.document_type != DOCUMENT_HANDOVER_RECORD:
            return super()._example_binding_values()
        return self.env[MODEL_HANDOVER_RECORD]._example_template_values(PRINT_LANGS[self.language or ""])

    def _starter(self):
        """A handover record template starts with the laboratory's letterhead, the title over the record's number, who
        handed over and who received in a table of labels and values, the samples and the signatures."""
        if self.document_type != DOCUMENT_HANDOVER_RECORD:
            return super()._starter()
        langs = PRINT_LANGS[self.language or ""]
        labels = self.env[MODEL_HANDOVER_RECORD]._template_labels_in(langs)
        reports = self.env[MODEL_TEST_REPORT]
        number, *scalars = [(name, labels[key]) for name, key in HANDOVER_SCALAR_BINDINGS.items()]
        return report_docx.starter(
            labels["title"],
            reports._letterhead(reports._labels_in(langs)),
            number,
            scalars,
            [("block", name, labels[key]) for name, key in HANDOVER_BLOCK_BINDINGS.items()],
            logo=reports._letterhead_logo(),
        )
