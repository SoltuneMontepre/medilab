import ast
from typing import TYPE_CHECKING, Any

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskBase
else:
    TaskBase = object

# Context of My Tasks opened by a claim: the claimed tasks, which its list shows first.
CLAIMED_TASKS_CONTEXT = "medilab_claimed_task_ids"
MY_TASKS_ACTION = "sol_laboratory.action_medilab_task_mine"


# Nhiệm Vụ: claiming a task opens My Tasks with the claimed task on top.
class TaskWorkspaceClaimed(models.Model, TaskBase):
    _inherit = MODEL_TASK

    def _claimed_action(self):
        """Say so and open My Tasks, which lists the claimed tasks first."""
        action = self.env["ir.actions.actions"]._for_xml_id(MY_TASKS_ACTION)
        action["context"] = {**ast.literal_eval(action["context"] or "{}"), CLAIMED_TASKS_CONTEXT: self.ids}
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"message": self.env._("Task claimed."), "type": "success", "next": action},
        }

    @api.model
    def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
        """A list the person has not sorted by a column shows the tasks they just claimed first."""
        parent: Any = super()
        result = parent.web_search_read(domain, specification, offset, limit, order, count_limit)
        claimed = self.env.context.get(CLAIMED_TASKS_CONTEXT)
        if claimed and not order and not offset:
            result["records"].sort(key=lambda record: record["id"] not in claimed)
        return result
