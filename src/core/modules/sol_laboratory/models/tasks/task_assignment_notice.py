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
    EVENT_TASK_QUEUED,
    EVENT_TASK_ROLE_UNSTAFFED,
)
from odoo.addons.sol_laboratory.services.staff_language import staff_env

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskAssignmentNoticeBase
else:
    TaskAssignmentNoticeBase = object


# Nhiệm Vụ: a person is told when someone else assigns them a task; claiming a task tells nobody.
class TaskAssignmentNotice(models.Model, TaskAssignmentNoticeBase):
    _inherit = MODEL_TASK

    @api.model_create_multi
    def create(self, vals_list):
        tasks = super().create(vals_list)
        tasks._notify_assignee()
        tasks._notify_unstaffed_role()
        tasks._notify_role_queue()
        return tasks

    def write(self, vals):
        before = {task: task.assignee_id for task in self} if "assignee_id" in vals else {}
        result = super().write(vals)
        moved = self.filtered(lambda task: task in before and task.assignee_id != before[task])
        moved._notify_assignee(with_reason="reassign_reason" in vals)
        return result

    def _notify_assignee(self, with_reason=False):
        """Tell the assignee of each task that another person assigned it to them, and why when the write moved it with a
        reason. Loading data tells nobody."""
        if self.env.su:
            return
        for task in self.sudo():
            assignee = task.assignee_id
            if not assignee.user_id or not task.assigned_by_id or task.assigned_by_id == assignee:
                continue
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
                continue
            stamp = fields.Datetime.to_string(fields.Datetime.now())
            env = staff_env(task.env, assignee.user_id)
            name = task.with_env(env).name
            reason = with_reason and task.reassign_reason
            # The person who assigned the task is the notice's author, which Discuss shows before its text.
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_TASK_ASSIGNED,
                task,
                f"task:{task.id}:assigned:{assignee.id}:{stamp}",
                lambda env, task=task, reason=reason: (
                    env._(
                        "%(task)s was assigned to you. Reason: %(reason)s", task=task.with_env(env).name, reason=reason
                    )
                    if reason
                    else env._("%(task)s was assigned to you.", task=task.with_env(env).name)
                ),
                subject=name,
                partners=assignee.user_id.partner_id,
            )

    def _notify_role_queue(self):
        """Tell the active holders of the role a new unassigned task is routed to that it waits in their queue, except
        the person whose action created it."""
        current = self.env[MODEL_PERSON]._current()
        for task in self.sudo().filtered(lambda item: item.type_id.route == "role" and not item.assignee_id):
            holders = task.type_id.role_id.person_ids.filtered(lambda person: person.active and person != current)
            partners = holders.user_id.partner_id
            if not partners:
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_TASK_QUEUED,
                task,
                f"task:{task.id}:queued",
                lambda env, task=task: env._(
                    "%s waits in your queue. Claim it to work on it.", task.with_env(env).name
                ),
                subject=lambda env, task=task: task.with_env(env).name,
                partners=partners,
            )

    def _notify_unstaffed_role(self):
        for task in self.sudo().filtered(lambda item: item.type_id.route == "role"):
            role = task.type_id.role_id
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
