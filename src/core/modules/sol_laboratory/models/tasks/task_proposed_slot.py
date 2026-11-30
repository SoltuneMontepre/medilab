from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE, MODEL_SAMPLE_TEST, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskProposedSlotBase
else:
    TaskProposedSlotBase = object


# Nhiệm Vụ: the slot the department's plan proposes for a testing task, shown to whom its sample test shows it.
class TaskProposedSlot(models.Model, TaskProposedSlotBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # Start of the slot the plan proposes for the task's sample test.
        proposed_start = fields.Datetime(compute="_compute_proposed_slot")
        # End of that slot.
        proposed_end = fields.Datetime(compute="_compute_proposed_slot")
        # Machine of that slot; empty when the way needs none.
        proposed_machine_id = fields.Many2one(MODEL_MACHINE, compute="_compute_proposed_slot")
        # How many samples the slot's interval holds.
        proposed_run_size = fields.Integer(compute="_compute_proposed_slot")
        # The start the slot had before the plan last moved it; empty when it has not moved since.
        proposed_previous_start = fields.Datetime(compute="_compute_proposed_slot")

    @api.depends_context("uid")
    def _compute_proposed_slot(self):
        tests = self.env[MODEL_SAMPLE_TEST]
        reader = tests._slot_reader()
        testing = self.sudo().filtered_domain(self._testing_domain())
        documents = {test.id: test for test in tests.sudo().browse(testing.mapped("document_id")).exists()}
        for task in self:
            test = documents.get(task.document_id) if task in testing else None
            proposal = test._proposed_booking() if test and test._shows_slot_to(*reader) else None
            task.update(
                {
                    "proposed_start": proposal.starts_at if proposal else False,
                    "proposed_end": proposal.ends_at if proposal else False,
                    "proposed_machine_id": proposal.machine_id if proposal else False,
                    "proposed_run_size": len(proposal._run_samples()) if proposal else 0,
                    "proposed_previous_start": proposal.previous_start if proposal else False,
                }
            )
