from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskTestingLogBase
else:
    TaskTestingLogBase = object


# Nhiệm Vụ: the entries of a testing task name its sample test, so the test's log shows who it moved to and when.
class TaskTestingLog(models.Model, TaskTestingLogBase):
    _inherit = MODEL_TASK

    def _audit_parents(self):
        parents = super()._audit_parents()
        testing = self.sudo().with_context(active_test=False).filtered_domain(self._testing_domain())
        parents.update({task.id: (MODEL_SAMPLE_TEST, task.document_id) for task in testing})
        return parents
