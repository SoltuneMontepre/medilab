from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TASK_TYPE, MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.constants.tasks import (
    DEPARTMENT_HANDOVER_CODE,
    HAND_OVER_ACTION,
    SAMPLES_STORED_TRIGGER,
)
from odoo.addons.sol_laboratory.models.sample_collection.sample_handover import HANDOVER_STATUSES
from odoo.addons.sol_laboratory.models.tasks.task import TASK_ACTION_CONTEXT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestHandoverTaskBase
else:
    TestRequestHandoverTaskBase = object


# Yêu Cầu Thử Nghiệm: its received samples wait in the central store as a task of the person who received them, until
# every one is handed over to each department that tests it.
class TestRequestHandoverTask(models.Model, TestRequestHandoverTaskBase):
    _name = MODEL_TEST_REQUEST
    _inherit = MODEL_TEST_REQUEST

    def _samples_to_hand_over(self):
        """The received samples of the requests that a department testing them has not been handed yet."""
        return self.sudo().sample_ids.filtered(
            lambda sample: sample.status in HANDOVER_STATUSES and sample.awaiting_handover
        )

    def _queue_department_handover(self, person):
        """Give the person who received samples of the requests a task to hand them over, one open task per request."""
        task_types = self.env[MODEL_TASK_TYPE].sudo().search([("trigger", "=", SAMPLES_STORED_TRIGGER)])
        if not person and "person" in task_types.mapped("route"):
            return
        tasks = self.env[MODEL_TASK].sudo()
        for request in self.sudo():
            if not request._samples_to_hand_over() or tasks._system_tasks_of(request, HAND_OVER_ACTION):
                continue
            tasks._create_for_event(SAMPLES_STORED_TRIGGER, document=request, assignee=person)

    def _start_department_handover(self):
        """Start the hand-over task of each request that is assigned to the current person, as work on its samples
        begins."""
        tasks = self.env[MODEL_TASK]
        for request in self.sudo():
            tasks.search(
                [
                    ("type_id.code", "=", DEPARTMENT_HANDOVER_CODE),
                    ("document_model", "=", MODEL_TEST_REQUEST),
                    ("document_id", "=", request.id),
                    ("status", "=", "assigned"),
                ]
            ).filtered("is_mine").action_start()

    def _close_department_handover(self):
        """End the hand-over task of each request with nothing left to hand over: done, or cancelled with the
        request."""
        tasks = self.env[MODEL_TASK]
        for request in self.sudo().filtered(lambda request: not request._samples_to_hand_over()):
            if request.status == "cancelled":
                tasks._cancel_for_document(request, HAND_OVER_ACTION)
            else:
                tasks._close_for_document(request, HAND_OVER_ACTION)

    def _get_task_action(self, action):
        """A hand-over task opens the request's samples still to hand over, where staff hand them over; any other task
        opens the request."""
        self.ensure_one()
        if action != HAND_OVER_ACTION:
            return self._get_records_action(context={TASK_ACTION_CONTEXT: action})
        samples = self._samples_to_hand_over() or self.sudo().sample_ids
        result = self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_sample")
        result.update(
            name=self.env._("Hand Over: %s", self.code),
            domain=[("id", "in", samples.ids)],
            context={"create": False, "delete": False},
        )
        return result
