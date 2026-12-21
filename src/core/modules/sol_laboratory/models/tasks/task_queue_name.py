from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_IR_MODULE_MODULE,
    MODEL_ROLE,
    MODEL_TASK,
)

QUEUE_NAME = "queue_name"

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_module_module as ModuleQueueNameBase
else:
    ModuleQueueNameBase = object


# Nhiệm Vụ: a task's queue name is stored in every language so that each reader groups by it in their own. A
# translation loaded or edited later bypasses the ORM's recompute, so those paths write it again.
class TaskQueueName(models.Model):
    _inherit = MODEL_TASK

    @api.model
    def _refresh_queue_names(self, domain=()):
        """Write the queue name of the tasks the domain selects again, in every installed language."""
        tasks = self.sudo().with_context(active_test=False).search(list(domain))
        if tasks:
            self.env.add_to_compute(tasks._fields[QUEUE_NAME], tasks)
            tasks.flush_recordset([QUEUE_NAME])


# Phòng Ban: editing a department's name in another language renames its queue there.
class DepartmentQueueName(models.Model):
    _inherit = MODEL_DEPARTMENT

    def update_field_translations(self, field_name, translations, source_lang=""):
        result = super().update_field_translations(field_name, translations, source_lang=source_lang)
        if field_name == "name":
            self.env[MODEL_TASK]._refresh_queue_names([("department_id", "in", self.ids)])
        return result


# Vai Trò: editing a role's name in another language renames its queue there.
class RoleQueueName(models.Model):
    _inherit = MODEL_ROLE

    def update_field_translations(self, field_name, translations, source_lang=""):
        result = super().update_field_translations(field_name, translations, source_lang=source_lang)
        if field_name == "name":
            self.env[MODEL_TASK]._refresh_queue_names([("role_id", "in", self.ids)])
        return result


# Phân Hệ: installing a language or loading a module's terms renames every queue in that language.
class ModuleQueueName(models.Model, ModuleQueueNameBase):
    _inherit = MODEL_IR_MODULE_MODULE

    def _load_module_terms(self, modules, langs, overwrite=False):
        result = super()._load_module_terms(modules, langs, overwrite=overwrite)
        if MODEL_TASK in self.env:
            self.env[MODEL_TASK]._refresh_queue_names()
        return result
