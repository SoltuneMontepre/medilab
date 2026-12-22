from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_NOTIFICATION,
    MODEL_PERSON,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_TASK_ASSIGNED,
    EVENT_TASK_ROLE_UNSTAFFED,
)
from odoo.addons.sol_laboratory.services.staff_language import staff_env

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskAssignmentNoticeBase
else:
    TaskAssignmentNoticeBase = object


# Nhiệm Vụ: a person is told when someone else assigns them a task, or the system gives them a task of a role they alone
# hold; claiming a task tells nobody.
class TaskAssignmentNotice(models.Model, TaskAssignmentNoticeBase):
    _inherit = MODEL_TASK

    @api.model_create_multi
    def create(self, vals_list):
        tasks = super().create(vals_list)
        tasks._notify_assignee()
        tasks._notify_unstaffed_role()
        return tasks

    def write(self, vals):
        before = {task: task.assignee_id for task in self} if "assignee_id" in vals else {}
        result = super().write(vals)
        moved = self.filtered(lambda task: task in before and task.assignee_id != before[task])
        moved._notify_assignee(with_reason="reassign_reason" in vals)
        return result

    @api.model
    def _create_for_event(self, trigger, document=None, **values):
        tasks = super()._create_for_event(trigger, document, **values)
        tasks._notify_sole_holder()
        return tasks

    def _notify_assignee(self, with_reason=False):
        """Tell the assignee of each task that another person assigned it to them, and why when the write moved it with a
        reason. Loading data tells nobody."""
        if self.env.su:
            return
        for task in self.sudo():
            assignee = task.assignee_id
            if assignee.user_id and task.assigned_by_id and task.assigned_by_id != assignee:
                self._tell_assignee(task, with_reason and task.reassign_reason)

    def _notify_sole_holder(self):
        """Tell the sole holder of a role whom the system gave a new task of the role that it was assigned to them,
        unless their own action created it. Loading data tells nobody."""
        if self.env.context.get("install_mode"):
            return
        actor = self.env[MODEL_PERSON]._current()
        for task in self.sudo().filtered(lambda item: item.type_id.route == "role" and not item.assigned_by_id):
            if task.assignee_id.user_id and task.assignee_id != actor:
                self._tell_assignee(task)

    @api.model
    def _tell_assignee(self, task, reason: str | bool = False):
        """Tell the task's assignee that it was assigned to them, with the reason of a move, unless an unread notice
        already does."""
        assignee = task.assignee_id
        # Writes to this task serialize on its row, so a competing assignment sees the prior open notice.
        already_notified = (
            self.env[MODEL_MAIL_NOTIFICATION]
            .sudo()
            .search_count(
                [
                    ("mail_message_id.model", "=", MODEL_TASK),
                    ("mail_message_id.res_id", "=", task.id),
                    ("mail_message_id.subtype_id.code", "=", EVENT_TASK_ASSIGNED),
                    ("res_partner_id", "=", assignee.user_id.partner_id.id),
                    ("is_read", "=", False),
                ]
            )
        )
        if already_notified:
            return
        stamp = fields.Datetime.to_string(fields.Datetime.now())
        env = staff_env(task.env, assignee.user_id)
        name = task.with_env(env).name
        # The person whose action assigned the task is the notice's author, which Discuss shows before its text.
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TASK_ASSIGNED,
            task,
            f"task:{task.id}:assigned:{assignee.id}:{stamp}",
            lambda env, task=task, reason=reason: (
                env._("%(task)s was assigned to you. Reason: %(reason)s", task=task.with_env(env).name, reason=reason)
                if reason
                else env._("%(task)s was assigned to you.", task=task.with_env(env).name)
            ),
            subject=name,
            partners=assignee.user_id.partner_id,
        )

    def _notify_unstaffed_role(self):
        if self.env.context.get("install_mode"):
            return
        for task in self.sudo().filtered(lambda item: item.type_id.route == "role"):
            role = task.role_id
            if role.sudo().person_ids.filtered(lambda person: person.active):
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_TASK_ROLE_UNSTAFFED,
                task,
                f"task:{task.id}:role_unstaffed",
                lambda env, task=task, role=role: env._(
                    "%(role)s has no active holders for %(task)s.", role=role.name, task=task.name
                ),
                subject=task.name,
            )
