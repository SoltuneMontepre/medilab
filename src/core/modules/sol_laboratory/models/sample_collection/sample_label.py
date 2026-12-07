from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_LABEL
from odoo.addons.sol_laboratory.services.label_text import fit_lines

if TYPE_CHECKING:
    from medilab_model_types import Model_report_sol_laboratory_report_sample_label as SampleLabelBase
else:
    SampleLabelBase = object

# The width in em of one line of a portion's department on its label, a little short of the line's 9.6 em.
DEPARTMENT_LINE_WIDTH = 9.3
# The lines the label gives a portion's department.
DEPARTMENT_LINES = 2


# Tem Mẫu
class SampleLabel(models.AbstractModel, SampleLabelBase):
    _name = MODEL_SAMPLE_LABEL
    _description = "Sample Label"

    @api.model
    def _get_report_values(self, docids, data=None):
        samples = self.env[MODEL_SAMPLE].browse(docids)._samples_for_labels()
        samples._mark_labels_printed()
        # Whoever prints labels prints the labels of the portions printing splits the sample into.
        portions = {sample.id: sample.sudo().portion_ids for sample in samples}
        return {
            "doc_ids": samples.ids,
            "doc_model": MODEL_SAMPLE,
            "docs": samples,
            "portions": portions,
            "department_label": self._department_label,
        }

    @api.model
    def _department_label(self, name):
        """The department's name as it fits the lines its portion's label gives it: shortened to whole words ending in
        "…" when it is longer, so the label never cuts a word."""
        return fit_lines(name, DEPARTMENT_LINE_WIDTH, DEPARTMENT_LINES)
