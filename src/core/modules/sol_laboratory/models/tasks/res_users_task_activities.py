from typing import TYPE_CHECKING

from odoo import models
from odoo.fields import Domain
from odoo.modules.module import get_module_icon

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_MODEL, MODEL_RES_USERS, MODEL_TASK
from odoo.addons.sol_laboratory.models.tasks.task import OPEN_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_res_users as ResUsersTaskActivitiesBase
else:
    ResUsersTaskActivitiesBase = object


# Người Dùng: the activities menu of the top bar lists the person's open tasks beside Odoo's activities.
class ResUsersTaskActivities(models.Model, ResUsersTaskActivitiesBase):
    _inherit = MODEL_RES_USERS

    def _get_activity_groups(self):
        groups = super()._get_activity_groups()
        group = self._task_activity_group()
        if group:
            groups.append(group)
        return groups

    def _task_activity_group(self):
        """The person's open tasks as a group of the activities menu: late before today, due today, or later or without
        a deadline. None when they have no open task or cannot read tasks."""
        tasks = self.env[MODEL_TASK]
        if not tasks.has_access("read"):
            return None
        mine = tasks.search(Domain("is_mine", "=", True) & Domain("status", "in", OPEN_STATUSES))
        if not mine:
            return None
        day_start, day_end = tasks._today_bounds()
        overdue = len(mine.filtered(lambda task: task.deadline and task.deadline < day_start))
        today = len(mine.filtered(lambda task: task.deadline and day_start <= task.deadline < day_end))
        model = self.env[MODEL_IR_MODEL]._get(MODEL_TASK)
        return {
            "id": model.id,
            "name": model.name,
            "model": MODEL_TASK,
            "type": "activity",
            "icon": get_module_icon("sol_laboratory"),
            "domain": [],
            "total_count": overdue + today,
            "today_count": today,
            "overdue_count": overdue,
            "planned_count": len(mine) - overdue - today,
            "view_type": "list",
            "activity_ids": [],
            "is_medilab_task": True,
        }
