from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_SAMPLE, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import RECOLLECTION_NEEDED_TRIGGER, REQUEST_RECOLLECTION_ACTION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleRecollectionTaskBase
else:
    SampleRecollectionTaskBase = object


# Mẫu: a sample put on hold insufficient, or whose delivery to a subcontractor failed, waits for the head of each
# department testing it in a task to ask for it to be collected again, until one of them asks or it no longer needs it.
class SampleRecollectionTask(models.Model, SampleRecollectionTaskBase):
    _inherit = MODEL_SAMPLE

    def _tell_department_heads(self):
        super()._tell_department_heads()
        self._open_recollection_tasks()

    def action_request_recollection(self):
        result = super().action_request_recollection()
        self.env[MODEL_TASK]._close_for_document(self, REQUEST_RECOLLECTION_ACTION)
        return result

    def action_receive_more(self, count, packaging_type, storage_location=None):
        result = super().action_receive_more(count, packaging_type, storage_location)
        self._cancel_unneeded_recollection_tasks()
        return result

    def _open_recollection_tasks(self, tests=None):
        """Give the head of each department testing the samples a task to ask for them to be collected again, unless
        the department has one open; with tests, only the departments of those tests, as a failed delivery names."""
        tasks = self.env[MODEL_TASK]
        for sample in self.sudo().filtered(lambda sample: sample._collectable_again()):
            departments = (
                self.env[MODEL_DEPARTMENT].union(
                    test._testing_department() for test in tests.sudo() if test.sample_id == sample
                )
                if tests
                else sample._test_departments()
            )
            asked = tasks._system_tasks_of(sample, REQUEST_RECOLLECTION_ACTION).department_id
            for department in departments - asked:
                tasks._create_for_event(
                    RECOLLECTION_NEEDED_TRIGGER, document=sample, department=department, **department._head_assignment()
                )

    def _cancel_unneeded_recollection_tasks(self):
        """Cancel the open tasks asking to collect again the samples that no longer need it: cancelled, received again,
        or with their tests in another dispatch or cancelled."""
        unneeded = self.sudo().filtered(lambda sample: not sample._collectable_again())
        if unneeded:
            self.env[MODEL_TASK]._cancel_for_document(unneeded, REQUEST_RECOLLECTION_ACTION)

    @api.model
    def _open_missing_recollection_tasks(self):
        """Give the heads the tasks of the samples already waiting to be asked for again without one: on hold and not
        asked for, or received with a failed delivery nobody asked for them after."""
        samples = self.sudo()
        samples.search(
            [("status", "=", "on_hold"), ("recollection_requested_at", "=", False)]
        )._open_recollection_tasks()
        delivered = samples.search(
            [
                ("status", "in", ("received", "in_department", "testing")),
                ("test_ids.dispatch_ids.status", "=", "cancelled"),
                ("test_ids.dispatch_ids.sent_date", "!=", False),
            ]
        )
        for sample in delivered:
            sample._open_recollection_tasks(sample._failed_deliveries().sample_test_ids)
