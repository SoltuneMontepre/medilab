from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_LABEL

if TYPE_CHECKING:
    from medilab_model_types import Model_report_sol_laboratory_report_sample_label as SampleLabelBase
else:
    SampleLabelBase = object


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
        return {"doc_ids": samples.ids, "doc_model": MODEL_SAMPLE, "docs": samples, "portions": portions}
