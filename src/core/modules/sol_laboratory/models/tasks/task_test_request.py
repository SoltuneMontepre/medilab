from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)

REQUEST_GROUPBY = "test_request_id"
# The context key the task list sends with the Requests option it shows while grouped by test request.
REQUEST_GROUP_ORDER_KEY = "request_group_order"
REQUEST_GROUP_DEFAULT = "recent"
# The order of the request groups for each option; tasks on no request come last.
REQUEST_GROUP_ORDERS = {
    "recent": "test_request_date:max DESC NULLS LAST, test_request_id:max DESC NULLS LAST",
    "urgent": "test_request_due:min ASC NULLS LAST, test_request_id:max DESC NULLS LAST",
    "oldest": "test_request_date:max ASC NULLS LAST, test_request_id:max ASC NULLS LAST",
}

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskTestRequestBase
else:
    TaskTestRequestBase = object


# Nhiệm Vụ: the test request a task works on, so the testers' tasks of one request list together for its heads.
class TaskTestRequest(models.Model, TaskTestRequestBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # The test request of the task's sample test, sample or request; empty for a task on anything else.
        test_request_id = fields.Many2one(
            MODEL_TEST_REQUEST,
            compute="_compute_test_request_id",
            compute_sudo=True,
            store=True,
            index="btree_not_null",
            string="Test Request",
        )
        # The date the task's test request was made.
        test_request_date = fields.Date(related="test_request_id.request_date", store=True, aggregator="max")
        # When the task's test request is due: its expected return date, or else the date the customer wants.
        test_request_due = fields.Date(
            compute="_compute_test_request_due", compute_sudo=True, store=True, aggregator="min"
        )

    @api.depends("document_model", "document_id")
    def _compute_test_request_id(self):
        for task in self:
            task.test_request_id = task._document_test_request()

    @api.depends("test_request_id.committed_date", "test_request_id.requested_date")
    def _compute_test_request_due(self):
        for task in self:
            request = task.test_request_id
            task.test_request_due = request.committed_date or request.requested_date

    @api.model
    def _get_read_group_order(self, dict_order, groupby, aggregates):
        """Grouped by test request, the requests come in the order the list's Requests option asks for: the newest
        first by default, the soonest due or the oldest. The tasks in each request keep the list's own order."""
        order = REQUEST_GROUP_ORDERS.get(self.env.context.get(REQUEST_GROUP_ORDER_KEY) or REQUEST_GROUP_DEFAULT)
        if list(groupby)[:1] == [REQUEST_GROUPBY] and order:
            return ", ".join([order, *groupby])
        return super()._get_read_group_order(dict_order, groupby, aggregates)

    @api.model
    def test_request_summary(self, request_ids):
        """What a test request's group in a task list tells: how many of the tasks the person sees are done out of
        those not cancelled, whatever the list's filter, and, when the person may open the request, its due date and
        the date it was made. {request id: {done, total, due, requested, can_open}}"""
        summary = {
            request_id: {"done": 0, "total": 0, "due": False, "requested": False, "can_open": False}
            for request_id in request_ids
        }
        groups = self._read_group(
            [("test_request_id", "in", list(request_ids)), ("status", "!=", "cancelled")],
            ["test_request_id", "status"],
            ["__count"],
        )
        for request, status, count in groups:
            summary[request.id]["total"] += count
            if status == "done":
                summary[request.id]["done"] += count
        requests = self.env[MODEL_TEST_REQUEST].browse(list(request_ids)).exists()._filtered_access("read")
        for request in requests:
            summary[request.id].update(
                {
                    "due": fields.Date.to_string(request.committed_date or request.requested_date),
                    "requested": fields.Date.to_string(request.request_date),
                    "can_open": True,
                }
            )
        return summary

    def _document_test_request(self):
        """The test request the task's document belongs to: a sample test's or a sample's, or the request itself."""
        if not self.document_id:
            return self.env[MODEL_TEST_REQUEST]
        if self.document_model == MODEL_SAMPLE_TEST:
            return self.env[MODEL_SAMPLE_TEST].browse(self.document_id).exists().sample_id.request_id
        if self.document_model == MODEL_SAMPLE:
            return self.env[MODEL_SAMPLE].browse(self.document_id).exists().request_id
        if self.document_model == MODEL_TEST_REQUEST:
            return self.env[MODEL_TEST_REQUEST].browse(self.document_id).exists()
        return self.env[MODEL_TEST_REQUEST]
