from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import (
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

    def _open_carry_task(self):
        """Put a carry task in the sample delivery staff queue, or assign it when a courier is already chosen."""
        self.ensure_one()
        dispatch = self.sudo()
        tasks = self.env[MODEL_TASK]._create_for_event(
            DISPATCH_DRAFTED_TRIGGER,
            document=dispatch,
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
            self._sync_carry_task(tasks)
        return tasks

    def _sync_carry_task(self, tasks=None):
        """Keep the open carry task's assignee in step with the draft dispatch's sample delivery staff."""
        self.ensure_one()
        open_tasks = tasks if tasks is not None else self.env[MODEL_TASK]._system_tasks_of(self, CARRY_ACTION)
        if not open_tasks:
            return
        courier = self.sudo().courier_id
        person = self.env[MODEL_PERSON]._current()
        synced = open_tasks.sudo().with_context(**{DISPATCH_TASK_SYNC: True})
        if courier:
            values: dict[str, object] = {
                "assignee_id": courier.id,
                "status": "assigned",
                "reassign_reason": False,
            }
            if not self.env.su and person:
                values["assigned_by_id"] = person.id
            synced.write(values)
            if not self.env.su:
                open_tasks.with_user(self.env.user)._notify_assignee()
        else:
            synced.write({"assignee_id": False, "assigned_by_id": False, "status": "open", "reassign_reason": False})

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
