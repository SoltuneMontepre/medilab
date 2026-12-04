from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_SAMPLE_TEST, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestAssignmentBase
else:
    SampleTestAssignmentBase = object


# Chỉ Tiêu Của Mẫu: who tests it, who assigned it and why its testing task was last moved, read from that task.
class SampleTestAssignment(models.Model, SampleTestAssignmentBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # The person who does the test: the assignee of its latest testing task.
        tester_id = fields.Many2one(MODEL_PERSON, string="Tester", compute="_compute_assignment")
        # The person who assigned the test's latest testing task.
        testing_assigned_by_id = fields.Many2one(MODEL_PERSON, string="Assigned By", compute="_compute_assignment")
        # Why the test's latest testing task was last moved to another person or department; empty for whoever is
        # neither in that task's department nor reads the task.
        testing_reassign_reason = fields.Text(string="Reassign Reason", compute="_compute_assignment")

    @api.depends_context("uid")
    def _compute_assignment(self):
        person = self.env[MODEL_PERSON]._current()
        for test in self:
            # Read with full rights, as a tester reads only their own tasks.
            task = test._origin._latest_testing_task() if test._origin else self.env[MODEL_TASK]
            test.tester_id = task.assignee_id
            test.testing_assigned_by_id = task.assigned_by_id
            test.testing_reassign_reason = task.reassign_reason if test._reads_reassign_reason(task, person) else False

    def _reads_reassign_reason(self, task, person):
        """The reason is free text, so only the people of the task's department and whoever reads the task, such as its
        head and the Lab Head, read it."""
        if not task:
            return False
        if person and task.department_id and person.department_id == task.department_id:
            return True
        return task.with_env(self.env).has_access("read")
