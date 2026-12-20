from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskStandardsBase
else:
    TaskStandardsBase = object


# Nhiệm Vụ: the standards of a testing task's sample test.
class TaskStandards(models.Model, TaskStandardsBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # The method, accreditation, regulation limit, LOD and LOQ of a testing task's sample test, with their
        # warnings; empty for any other task.
        standards_html = fields.Html(string="Standards", compute="_compute_standards_html", sanitize=False)

    @api.depends_context("lang")
    @api.depends("document_model", "document_id", "action", "type_id", "linked_by_system")
    def _compute_standards_html(self):
        # As for the method's steps, only the hop to the test runs as superuser, and nothing but its standards is shown.
        testing = self.filtered_domain(self._testing_domain())
        for task in self:
            test = self.env[MODEL_SAMPLE_TEST].sudo().browse(task.document_id).exists() if task in testing else None
            task.standards_html = test._standards_markup(test._standards()) if test else False

    def _standards(self):
        """The standards of a testing task's sample test as plain values; None for any other task."""
        self.ensure_one()
        if not self.filtered_domain(self._testing_domain()):
            return None
        test = self.env[MODEL_SAMPLE_TEST].sudo().browse(self.document_id).exists()
        return test._standards() if test else None
