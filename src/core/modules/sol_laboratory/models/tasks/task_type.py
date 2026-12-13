from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_ROLE,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.tasks import MANUAL_TRIGGER, SAMPLE_DELIVERY_TASK_TYPES
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_ROLE
from odoo.addons.sol_laboratory.services.model_lookup import record_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task_type as TaskTypeBase
else:
    TaskTypeBase = object

EDITABLE_FIELDS = {"route", "role_id", "deadline_hours"}


# Loại Nhiệm Vụ
class TaskType(models.Model, TaskTypeBase):
    _name = MODEL_TASK_TYPE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Task Type"
    _order = "name"
    _rec_names_search = ("name", "code")
    _permission_actions = ("edit",)

    if not TYPE_CHECKING:
        # Unique code of the task type.
        code = fields.Char(required=True, readonly=True, copy=False, index="trigram")
        # Task type name in each language.
        name = fields.Char(required=True, readonly=True, translate=True, index="trigram")
        # Event that creates its tasks, such as sample_received; manual for tasks people create.
        trigger = fields.Char(required=True, readonly=True, default=MANUAL_TRIGGER)
        # Technical name of the document its tasks open, such as medilab.sample.test.
        document_model = fields.Char(string="Document Type", readonly=True)
        # Action its tasks open on the document, such as enter_result or sign.
        action = fields.Char(readonly=True)
        # Where a new task goes: a department, a role's holders, the administrators, or the person it names.
        route = fields.Selection(
            [
                ("department", "Department queue"),
                ("role", "Holders of a role"),
                ("administrator", "Administrators"),
                ("person", "A person"),
            ],
            required=True,
            default="department",
        )
        # The role whose holders receive the task when the route is role.
        role_id = fields.Many2one(MODEL_ROLE, ondelete="restrict", index="btree_not_null")
        # Hours from creation to the deadline, when the document gives no due date.
        deadline_hours = fields.Integer(string="Default Deadline (Hours)")
        # Tasks of this type.
        task_ids = fields.One2many(MODEL_TASK, "type_id", string="Tasks")

    _code_unique = models.Constraint("UNIQUE(code)", "A task type with this code already exists.")
    _deadline_hours_positive = models.Constraint(
        "CHECK(deadline_hours IS NULL OR deadline_hours >= 0)", "The default deadline cannot be negative."
    )

    @api.constrains("route", "role_id")
    def _check_route_role(self):
        for task_type in self:
            if task_type.route == "role" and not task_type.role_id:
                raise ValidationError(self.env._("Choose the role whose holders receive tasks of %s.", task_type.name))
            if task_type.route != "role" and task_type.role_id:
                raise ValidationError(self.env._("Only a task type routed to a role names a role."))

    def write(self, vals):
        if not self.env.su and set(vals) - EDITABLE_FIELDS:
            raise UserError(
                self.env._("Task types come with the modules; only their route, role and default deadline can change.")
            )
        if vals.get("route", "role") != "role":
            vals = {**vals, "role_id": False}
        following = {
            task_type: task_type.task_ids.filtered(
                lambda task, task_type=task_type: task.status == "open" and task.role_id == task_type.role_id
            )
            for task_type in self
        }
        result = super().write(vals)
        # Open tasks that follow their type's role move with it; a task routed to another role keeps it.
        for task_type, tasks in following.items():
            tasks.sudo().write({"role_id": task_type.role_id.id})
        return result

    @api.model
    def _route_to_sample_delivery_role(self, role, previous=None):
        """Route the sample delivery task types to role, except those the administrator routed elsewhere than the
        administrators' role or the previous sample delivery staff role."""
        if not role:
            return
        replaceable = self.env.ref(ADMINISTRATOR_ROLE) | (previous or self.env[MODEL_ROLE])
        for xml_id in SAMPLE_DELIVERY_TASK_TYPES:
            found = self.env.ref(xml_id, raise_if_not_found=False)
            if not found:
                continue
            task_type = record_as(found, self.env[MODEL_TASK_TYPE])
            if task_type.route == "role" and task_type.role_id in replaceable:
                task_type.sudo().write({"role_id": role.id})
