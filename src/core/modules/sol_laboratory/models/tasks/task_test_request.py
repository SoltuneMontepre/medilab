from collections import defaultdict
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.models.tasks.task import OPEN_STATUSES
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model

REQUEST_GROUPBY = "test_request_id"
# Paths from a task's document to its test request, tried in turn.
REQUEST_PATHS = (("request_id",), ("sample_test_id", "sample_id", "request_id"), ("sample_id", "request_id"))
# The documents whose change requests belong to their test request.
CHANGED_DOCUMENTS = (MODEL_TEST_RESULT, MODEL_TEST_REPORT)
# The context key the task list sends with the order option the person chose for its test requests.
REQUEST_GROUP_ORDER_KEY = "request_group_order"
REQUEST_GROUP_DEFAULT = "recent"
# The order of the request groups for each option; tasks on no request come last.
REQUEST_GROUP_ORDERS = {
    "recent": "test_request_date:max DESC NULLS LAST, test_request_id:max DESC NULLS LAST",
    "urgent": "test_request_due:min ASC NULLS LAST, test_request_id:max DESC NULLS LAST",
    "oldest": "test_request_date:max ASC NULLS LAST, test_request_id:max ASC NULLS LAST",
}


def _created(task):
    return task.create_date.timestamp()


# How tasks, and the groups of a request's tasks by their first task, sort for each Requests option.
def _recent_key(task):
    return -_created(task), -task.id


def _urgent_key(task):
    return not task.deadline, task.deadline.timestamp() if task.deadline else 0, -_created(task), -task.id


def _oldest_key(task):
    return _created(task), task.id


if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskTestRequestBase
else:
    TaskTestRequestBase = object


# Nhiệm Vụ: the test request a task works on, so the testers' tasks of one request list together for its heads.
class TaskTestRequest(models.Model, TaskTestRequestBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # The test request of the task's sample test, sample, result, report or request, or of the result or report its
        # change request changes; empty for a task on anything else.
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
    def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
        """A task list the person has not sorted by a column lists the tasks of a test request together when it shows
        more than one of them, in the order its Requests option asks for; a request's single task lists on its own."""
        mode = self.env.context.get(REQUEST_GROUP_ORDER_KEY)
        if order or mode not in REQUEST_GROUP_ORDERS:
            return super().web_search_read(domain, specification, offset, limit, order, count_limit)
        ids = self._request_cluster_ids(domain, mode)
        page = self.browse(ids[offset : offset + limit if limit else None])
        values = page.web_read(specification) if page else []
        return self._format_web_search_read_results(domain, values, offset, limit, count_limit)

    @api.model
    def _request_cluster_ids(self, domain, mode):
        """The ids of the tasks the domain finds, a test request's tasks next to each other when there are several:
        newest first by each request's latest task, most urgent first by its earliest deadline, or oldest first by its
        first task."""
        tasks = self.search_fetch(domain, ["create_date", "deadline", "test_request_id"], order="id")
        by_request = defaultdict(list)
        clusters = []
        for task in tasks:
            if task.test_request_id:
                by_request[task.test_request_id.id].append(task)
            else:
                clusters.append([task])
        for members in by_request.values():
            clusters.extend([members] if len(members) > 1 else [[member] for member in members])

        task_key = {"urgent": _urgent_key, "oldest": _oldest_key}.get(mode, _recent_key)
        for members in clusters:
            members.sort(key=task_key)
        clusters.sort(key=lambda members: task_key(members[0]))
        return [task.id for members in clusters for task in members]

    @api.model
    def test_request_summary(self, request_ids):
        """What a test request's group in a task list tells: how many of the tasks the person sees are done out of
        those not cancelled, whatever the list's filter, and, when the person may open the request, its due date and
        the date it was made, and how many of its tasks wait for the person. {request id: {name, done, total, waiting,
        due, requested, can_open}}"""
        summary = {
            request.id: {
                "name": request.display_name,
                "done": 0,
                "total": 0,
                "waiting": 0,
                "due": False,
                "requested": False,
                "can_open": False,
            }
            for request in self.env[MODEL_TEST_REQUEST].sudo().browse(list(request_ids)).exists()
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
        waiting = self._read_group(
            Domain("test_request_id", "in", list(request_ids)) & self._waiting_for_me_domain(),
            ["test_request_id"],
            ["__count"],
        )
        for request, count in waiting:
            summary[request.id]["waiting"] = count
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

    @api.model
    def _waiting_for_me_domain(self):
        """The tasks that wait for the current person: their own open ones and the ones they can claim."""
        return (Domain("is_mine", "=", True) & Domain("status", "in", OPEN_STATUSES)) | Domain("in_my_queue", "=", True)

    def _document_test_request(self):
        """The test request the task's document belongs to: the request itself, or the request its document names
        directly or through its sample test or sample, such as a result to approve, a report to sign or a sample to
        receive. A change request belongs to the request of the result or report it changes."""
        requests = self.env[MODEL_TEST_REQUEST]
        if not self.document_model or not self.document_id or self.document_model not in self.env:
            return requests
        document = dynamic_model(self.env, self.document_model).browse(self.document_id).exists()
        if document and document._name == MODEL_CHANGE_REQUEST:
            change_request = self.env[MODEL_CHANGE_REQUEST].browse(document.ids)
            if change_request.document_model not in CHANGED_DOCUMENTS:
                return requests
            changed = dynamic_model(self.env, change_request.document_model)
            document = changed.browse(change_request.document_id).exists()
        if not document:
            return requests
        if document._name == MODEL_TEST_REQUEST:
            return requests.browse(document.ids)
        for path in REQUEST_PATHS:
            field = document._fields.get(path[0])
            if field and field.type == "many2one":
                linked = document.mapped(".".join(path))
                if isinstance(linked, models.BaseModel) and linked._name == MODEL_TEST_REQUEST:
                    return requests.browse(linked.ids[:1])
        return requests
