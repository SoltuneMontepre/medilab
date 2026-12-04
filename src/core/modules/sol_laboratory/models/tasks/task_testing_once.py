from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import TESTING_ACTION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskTestingOnceBase
else:
    TaskTestingOnceBase = object


# Nhiệm Vụ: a sample test has one open testing task, so one tester claims its work.
class TaskTestingOnce(models.Model, TaskTestingOnceBase):
    _inherit = MODEL_TASK

    @api.constrains("status", "document_model", "document_id", "action", "type_id", "linked_by_system")
    def _check_one_open_testing_task(self):
        tasks = self.sudo()
        domain = tasks._system_tasks_domain(MODEL_SAMPLE_TEST, TESTING_ACTION)
        for task in tasks.filtered_domain(domain):
            if tasks.search_count(domain & Domain("document_id", "=", task.document_id), limit=2) > 1:
                test = self.env[MODEL_SAMPLE_TEST].sudo().browse(task.document_id)
                raise ValidationError(self.env._("%s already has an open testing task.", test.display_name))
