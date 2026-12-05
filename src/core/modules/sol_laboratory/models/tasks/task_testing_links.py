from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_READER_GROUP, TEST_RESULT_READER_GROUP

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskTestingLinksBase
else:
    TaskTestingLinksBase = object


# Nhiệm Vụ: a testing task links to its sample test, the test request, every booking attempt, the results and the report.
class TaskTestingLinks(models.Model, TaskTestingLinksBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # The sample test the testing task tests; empty for any other task.
        sample_test_id = fields.Many2one(
            MODEL_SAMPLE_TEST, compute="_compute_testing_links", compute_sudo=True, string="Test"
        )
        # The test request of that sample test.
        test_request_id = fields.Many2one(
            MODEL_TEST_REQUEST, compute="_compute_testing_links", compute_sudo=True, string="Test Request"
        )
        # Every booking of the sample test, cancelled ones included.
        test_booking_ids = fields.Many2many(
            MODEL_MACHINE_BOOKING, compute="_compute_testing_links", compute_sudo=True, string="Booking Attempts"
        )
        # Results of the sample test, each with the booking it was measured in.
        test_result_ids = fields.Many2many(
            MODEL_TEST_RESULT,
            compute="_compute_testing_links",
            compute_sudo=True,
            string="Results",
            groups=TEST_RESULT_READER_GROUP,
        )
        # The latest report of the test request.
        test_report_id = fields.Many2one(
            MODEL_TEST_REPORT,
            compute="_compute_testing_links",
            compute_sudo=True,
            string="Test Report",
            groups=TEST_REPORT_READER_GROUP,
        )

    @api.depends("document_model", "document_id", "type_id")
    def _compute_testing_links(self):
        testing = self.sudo().filtered_domain(self._testing_domain())
        empty = self.env[MODEL_SAMPLE_TEST].sudo()
        tests = {test.id: test for test in empty.browse(testing.mapped("document_id")).exists()}
        for task in self:
            test = tests.get(task.document_id, empty) if task in testing else empty
            request = test.sample_id.request_id
            task.update(
                {
                    "sample_test_id": test.id,
                    "test_request_id": request.id,
                    "test_booking_ids": test.booking_ids.sorted("id", reverse=True).ids,
                    "test_result_ids": test.result_ids.ids,
                    "test_report_id": request.report_ids.sorted("id", reverse=True)[:1].id,
                }
            )
