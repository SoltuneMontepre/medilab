from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_LABEL
from odoo.addons.sol_laboratory.services.label_text import fit_lines

if TYPE_CHECKING:
    from medilab_model_types import Model_report_sol_laboratory_report_sample_label as SampleLabelBase
else:
    SampleLabelBase = object

# The width in em of one line of a portion's department on its label: the label's 22 mm text column less its 1 mm
# padding, laid out in 133% of that width in the 8 pt type the PDF renderer prints at 8.25 pt, is 9.6 em, kept a
# little short of it.
DEPARTMENT_LINE_WIDTH = 9.5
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
            "department_lines": self._department_lines,
        }

    @api.model
    def _department_lines(self, name):
        """The lines of the department's name on its portion's label, shortened with "…" when it is longer."""
        return fit_lines(name, DEPARTMENT_LINE_WIDTH, DEPARTMENT_LINES)
