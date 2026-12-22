from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.approvals import (
    DECISION_SIGNED,
    STATE_APPROVED,
    STATE_REJECTED,
    STATE_REQUESTED,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import CHANGE_REQUEST_APPROVAL_TRIGGER, SIGNING_ACTION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request as ChangeRequestTaskBase
else:
    ChangeRequestTaskBase = object


# Yêu Cầu Thay Đổi: a request waits for its chain in a task of the role whose level signs it next, done once the chain
# approves or rejects it.
class ChangeRequestTask(models.Model, ChangeRequestTaskBase):
    _inherit = MODEL_CHANGE_REQUEST

    @api.model_create_multi
    def create(self, vals_list):
        requests = super().create(vals_list)
        requests._open_approval_task()
        return requests

    def _approval_record(self, level, decision, reason=False):
        # A signature does the work of its level's task, so the task is done for the signer before the next level's opens.
        super()._approval_record(level, decision, reason)
        if decision == DECISION_SIGNED:
            self.env[MODEL_TASK]._close_for_document(self, SIGNING_ACTION)

    def _approval_set_state(self, state):
        super()._approval_set_state(state)
        if state in (STATE_APPROVED, STATE_REJECTED):
            self.env[MODEL_TASK]._close_for_document(self, SIGNING_ACTION)
        else:
            self._open_approval_task()

    def _open_approval_task(self):
        """Give each requested change request a task for the role of the level that signs it next, unless it has one for
        that role, and cancel the one left for another level's role. A request whose chain has no level left to sign
        gets its task in the queue of the task type's role."""
        tasks = self.env[MODEL_TASK]
        for request in self.sudo().filtered(lambda request: request.status == STATE_REQUESTED):
            role = request._approval_next_level(request._approval_open_rows()).role_id
            open_tasks = tasks._system_tasks_of(request, SIGNING_ACTION)
            stale = open_tasks.filtered(
                lambda task: bool(role) and task.type_id.route == "role" and task.role_id != role
            )
            stale.write({"status": "cancelled"})
            if not open_tasks - stale:
                tasks._create_for_event(
                    CHANGE_REQUEST_APPROVAL_TRIGGER, document=request, role=role, note=request.requested_change
                )
