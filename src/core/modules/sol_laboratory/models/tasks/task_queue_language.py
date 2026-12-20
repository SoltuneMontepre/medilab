from typing import TYPE_CHECKING

from odoo import models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_ROLE, MODEL_TASK
from odoo.addons.sol_laboratory.constants.xml_ids import MODULE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskQueueLanguageBase
else:
    TaskQueueLanguageBase = object


# Nhiệm Vụ: the queue's name kept in step with the translations a module loads.
class TaskQueueLanguage(models.Model, TaskQueueLanguageBase):
    _inherit = MODEL_TASK

    def _name_queues_after_translations(self, modules):
        """Name again the queues named after a department or a role of these modules, or by the modules' own text.
        Loading a module's translations names its records in a language without a write, so nothing else recomputes
        the tasks created before, such as those of a data file, loaded before its module's translations."""
        named = (
            self.env["ir.model.data"]
            .sudo()
            .search_fetch(
                [("module", "in", modules), ("model", "in", (MODEL_DEPARTMENT, MODEL_ROLE))], ["model", "res_id"]
            )
        )
        departments = named.filtered(lambda data: data.model == MODEL_DEPARTMENT).mapped("res_id")
        roles = named.filtered(lambda data: data.model == MODEL_ROLE).mapped("res_id")
        domain = Domain("department_id", "in", departments) | Domain("role_id", "in", roles)
        if MODULE in modules:
            domain |= Domain("type_id.route", "=", "administrator")
        tasks = self.sudo().search(domain)
        self.env.add_to_compute(self._fields["queue_name"], tasks)
