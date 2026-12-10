from typing import TYPE_CHECKING

from odoo import api, models
from odoo.tools.safe_eval import safe_eval

from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PERSON,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import CARRY_ACTION, DISPATCH_DRAFTED_TRIGGER
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchTaskBase
else:
    SubcontractDispatchTaskBase = object

# Prevents a sync loop between a draft dispatch's courier and its carry task's assignee.
DISPATCH_TASK_SYNC = "medilab_dispatch_task_sync"


# Phiếu Gửi Thầu Phụ: the carry task queued for sample delivery staff while a dispatch is a draft.
class SubcontractDispatchTask(models.Model, SubcontractDispatchTaskBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    @api.model_create_multi
    def create(self, vals_list):
        dispatches = super().create(vals_list)
        for dispatch in dispatches:
            if dispatch.status == "draft":
                dispatch._open_carry_task()
        return dispatches

    def write(self, vals):
        sync_courier = "courier_id" in vals and not self.env.context.get(DISPATCH_TASK_SYNC)
        before = (
            {dispatch.id: dispatch.courier_id for dispatch in self if dispatch.status == "draft"}
            if sync_courier
            else {}
        )
        result = super().write(vals)
        if sync_courier:
            for dispatch in self:
                if dispatch.id in before and dispatch.courier_id != before[dispatch.id]:
                    dispatch._sync_carry_task()
        if "status" in vals:
            if vals["status"] == "sent":
                self.env[MODEL_TASK]._close_for_document(self, CARRY_ACTION)
            elif vals["status"] == "cancelled":
                self.env[MODEL_TASK]._cancel_for_document(self, CARRY_ACTION)
        return result

    def _carry_department(self):
        """Department used when the carry task type is routed to a department queue."""
        self.ensure_one()
        dispatch = self.sudo()
        test = dispatch.sample_test_ids[:1]
        return (
            (test and test._testing_department())
            or dispatch.courier_id.department_id
            or self.env[MODEL_PERSON]._current().department_id
            or self.env[MODEL_DEPARTMENT].sudo().search(safe_eval(DEPARTMENT_DOMAIN), limit=1)
        )

    def _carry_assignee(self):
        """Assignee used when the carry task type is routed directly to a person."""
        self.ensure_one()
        dispatch = self.sudo()
        return dispatch.courier_id or self.env[MODEL_PERSON]._current() or dispatch._sample_delivery_staff()[:1]

    def _open_carry_task(self, notify=True):
        """Put a carry task in the configured queue, or assign it when a courier is already chosen."""
        self.ensure_one()
        existing = self.env[MODEL_TASK]._system_tasks_of(self, CARRY_ACTION)
        if existing:
            return existing
        dispatch = self.sudo()
        tasks = self.env[MODEL_TASK]._create_for_event(
            DISPATCH_DRAFTED_TRIGGER,
            document=dispatch,
            department=dispatch._carry_department(),
            assignee=dispatch._carry_assignee(),
            name=in_every_language(
                self.env,
                lambda lang: self.with_context(lang=lang).env._(
                    "Carry dispatch %(code)s to %(subcontractor)s",
                    code=dispatch.code,
                    subcontractor=dispatch.subcontractor_id.with_context(lang=lang).name,
                ),
            ),
        )
        if tasks and dispatch.courier_id:
            self._sync_carry_task(tasks, notify=notify)
        return tasks

    def _sync_carry_task(self, tasks=None, notify=True):
        """Keep the open carry task's assignee in step with the draft dispatch's sample delivery staff."""
        self.ensure_one()
        open_tasks = tasks if tasks is not None else self.env[MODEL_TASK]._system_tasks_of(self, CARRY_ACTION)
        if not open_tasks:
            return self._open_carry_task(notify=notify)
        courier = self.sudo().courier_id
        person = self.env[MODEL_PERSON]._current()
        synced = open_tasks.sudo().with_context(**{DISPATCH_TASK_SYNC: True})
        if courier:
            values: dict[str, object] = {
                "assignee_id": courier.id,
                "status": "assigned",
                "reassign_reason": False,
            }
            if notify and not self.env.su and person:
                values["assigned_by_id"] = person.id
            synced.write(values)
            if notify and not self.env.su:
                open_tasks.with_user(self.env.user)._notify_assignee()
        else:
            queue_tasks = synced.filtered(lambda task: task.type_id.route != "person" or bool(task.department_id))
            person_tasks = synced - queue_tasks
            if queue_tasks:
                queue_tasks.write(
                    {"assignee_id": False, "assigned_by_id": False, "status": "open", "reassign_reason": False}
                )
            if person_tasks:
                fallback = person or self._sample_delivery_staff()[:1]
                if fallback:
                    person_tasks.write(
                        {
                            "assignee_id": fallback.id,
                            "assigned_by_id": False,
                            "status": "assigned",
                            "reassign_reason": False,
                        }
                    )
        return open_tasks

    @api.model
    def _follow_assignment(self, tasks):
        """Claiming or assigning a dispatch carry task sets the draft dispatch's sample delivery staff."""
        if self.env.context.get(DISPATCH_TASK_SYNC):
            return
        carry_tasks = tasks.sudo().filtered_domain(
            self.env[MODEL_TASK]._system_tasks_domain(MODEL_SUBCONTRACT_DISPATCH, CARRY_ACTION)
        )
        for task in carry_tasks:
            dispatch = self.sudo().browse(task.document_id).exists()
            if dispatch and dispatch.status == "draft" and dispatch.courier_id != task.assignee_id:
                dispatch.with_context(**{DISPATCH_TASK_SYNC: True}).write({"courier_id": task.assignee_id.id or False})
