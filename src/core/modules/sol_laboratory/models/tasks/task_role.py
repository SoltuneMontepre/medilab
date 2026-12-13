from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskRoleBase
else:
    TaskRoleBase = object


# Nhiệm Vụ: the role whose holders see, claim and are told of a task its type routes to a role. It is the type's role
# unless the feature creating the task names the role of the person who must act, such as a quotation's signing level.
class TaskRole(models.Model, TaskRoleBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # Role whose holders receive the task while its type routes to a role.
        role_id = fields.Many2one(
            MODEL_ROLE,
            string="Role",
            compute="_compute_role_id",
            store=True,
            readonly=False,
            precompute=True,
            ondelete="restrict",
            index="btree_not_null",
        )

    @api.depends("type_id")
    def _compute_role_id(self):
        for task in self:
            task.role_id = task.type_id.role_id if task.type_id.route == "role" else False
