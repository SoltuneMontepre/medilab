from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_TASK, MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.constants.tasks import DEPARTMENT_HANDOVER_CODE
from odoo.addons.sol_laboratory.models.sample_collection.sample_handover import HANDOVER_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskDepartmentHandoverBase
else:
    TaskDepartmentHandoverBase = object


# Nhiệm Vụ: a department handover task lists the received samples of its test request in the handover table.
class TaskDepartmentHandover(models.Model, TaskDepartmentHandoverBase):
    _name = MODEL_TASK
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # True for a department handover task on a test request.
        is_department_handover = fields.Boolean(compute="_compute_is_department_handover")
        # The received samples of the request the task hands over.
        handover_sample_ids = fields.Many2many(
            MODEL_SAMPLE,
            compute="_compute_handover_sample_ids",
            string="Samples",
            groups="sol_laboratory.group_permission_sample_read_all",
        )

    @api.depends("type_id", "document_model", "document_id")
    def _compute_is_department_handover(self):
        for task in self:
            task.is_department_handover = task._is_department_handover()

    @api.depends("type_id", "document_model", "document_id")
    def _compute_handover_sample_ids(self):
        for task in self:
            task.handover_sample_ids = (
                task._handover_table_samples() if task._is_department_handover() else self.env[MODEL_SAMPLE]
            )

    def _is_department_handover(self):
        self.ensure_one()
        task = self.sudo()
        return (
            task.type_id.code == DEPARTMENT_HANDOVER_CODE
            and bool(task.document_id)
            and task.document_model == MODEL_TEST_REQUEST
        )

    def _handover_table_samples(self):
        self.ensure_one()
        if not self._is_department_handover():
            return super()._handover_table_samples()
        request = self.env[MODEL_TEST_REQUEST].sudo().browse(self.document_id)
        return request.sample_ids.filtered(lambda sample: sample.status in HANDOVER_STATUSES).sorted("code")
