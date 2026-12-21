from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TEST_REQUEST_COUNTER_RECEPTION
from odoo.addons.sol_laboratory.constants.tasks import (
    SAMPLE_COLLECTION_CODE,
    SAMPLE_RECEPTION_ACTION,
    SAMPLE_RECEPTION_TRIGGER,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestCollectionBase
else:
    TestRequestCollectionBase = object


# Yêu Cầu Thử Nghiệm: sample collection appointment, collector and customer contact shown on the request.
class TestRequestCollection(models.Model, TestRequestCollectionBase):
    _inherit = MODEL_TEST_REQUEST

    if not TYPE_CHECKING:
        # Number of sample collection tasks created for this request.
        collection_task_count = fields.Integer(compute="_compute_collection_info", compute_sudo=True)
        # Scheduled appointment window of the current or latest sample collection task.
        collection_appointment_display = fields.Char(
            string="Collection Appointment", compute="_compute_collection_info", compute_sudo=True
        )
        # Address where samples are collected for this request.
        collection_place = fields.Char(
            string="Collection Address", compute="_compute_collection_info", compute_sudo=True
        )
        # Sample delivery staff member assigned to the collection task.
        collection_assignee_id = fields.Many2one(
            MODEL_PERSON, string="Collector", compute="_compute_collection_info", compute_sudo=True
        )
        # True when the current user can open the sample collection tasks linked to this request.
        can_open_collection_tasks = fields.Boolean(compute="_compute_can_open_collection_tasks")
        # Name and phone number of the request's contact: its report recipient, or else the customer.
        customer_contact_display = fields.Char(string="Customer Contact", compute="_compute_customer_contact_display")
        # True when the current user claimed a collection of the request and may start it.
        can_start_collection = fields.Boolean(compute="_compute_collection_trip_actions")
        # True when the current user is collecting the request's samples and may open the handover record they fill.
        can_open_trip_record = fields.Boolean(compute="_compute_collection_trip_actions")
        # True while a sample of the request is being collected at the customer's site.
        collection_under_way = fields.Boolean(compute="_compute_collection_under_way")
        # True once the customer signed a handover record of the collection the current user took.
        trip_signed = fields.Boolean(compute="_compute_collection_trip_actions")
        # True when the current user may confirm that the request's collected samples arrived at the laboratory.
        can_confirm_collection_arrival = fields.Boolean(compute="_compute_collection_trip_actions")
        # True when the current user may record that their started collection of the request failed.
        can_fail_collection = fields.Boolean(compute="_compute_collection_trip_actions")

    def _collection_tasks_by_request(self, tasks):
        """Return matching sample collection tasks indexed by request id."""
        task_type = self.env[MODEL_TASK_TYPE].sudo().search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1)
        all_tasks = (
            tasks.search(
                [
                    ("type_id", "=", task_type.id),
                    ("document_model", "=", MODEL_TEST_REQUEST),
                    ("document_id", "in", self.ids),
                ],
                order="id desc",
            )
            if self.ids and task_type
            else tasks.browse()
        )
        by_request = {}
        for task in all_tasks:
            by_request.setdefault(task.document_id, tasks.browse())
            by_request[task.document_id] |= task
        return by_request

    @api.depends("status")
    @api.depends_context("lang", "tz")
    def _compute_collection_info(self):
        tasks = self.env[MODEL_TASK].sudo()
        by_request = self._collection_tasks_by_request(tasks)
        for request in self:
            req_tasks = by_request.get(request.id, tasks)
            open_tasks = req_tasks.filtered(lambda t: t.status not in ("done", "cancelled"))
            current = (open_tasks or req_tasks)[:1]
            request.collection_task_count = len(req_tasks)
            request.collection_appointment_display = current._appointment_display() if current else False
            request.collection_place = current.place if current else False
            request.collection_assignee_id = current.assignee_id if current else False

    @api.depends("status")
    @api.depends_context("uid")
    def _compute_can_open_collection_tasks(self):
        tasks = self.env[MODEL_TASK]
        by_request = self._collection_tasks_by_request(tasks)
        for request in self:
            request.can_open_collection_tasks = bool(by_request.get(request.id))

    @api.depends("sample_ids.status")
    def _compute_collection_under_way(self):
        for request in self:
            request.collection_under_way = any(sample.status == "collecting" for sample in request.sudo().sample_ids)

    def _check_no_collection_under_way(self):
        """A request is cancelled once its collection is undone or recorded as failed, not while staff are at the
        customer's site."""
        for request in self:
            if request.collection_under_way:
                raise UserError(
                    self.env._(
                        "The samples of %s are being collected. Undo the start or record the collection as failed "
                        "before cancelling it.",
                        request.display_name,
                    )
                )

    @api.depends("status", "sample_ids.status")
    @api.depends_context("uid")
    def _compute_collection_trip_actions(self):
        for request in self:
            task = request._my_collection_task()
            request.can_start_collection = task.can_start
            request.can_open_trip_record = task.status == "in_progress" and task.can_open_trip_record
            request.trip_signed = task.trip_signed
            request.can_confirm_collection_arrival = task.can_confirm_arrival and task.trip_signed
            request.can_fail_collection = task.can_fail_collection

    def _my_collection_task(self):
        """The open collection task of the request that the current user claimed, which the request's form offers the
        actions of, or none."""
        self.ensure_one()
        tasks = self.env[MODEL_TASK]
        person = self.env[MODEL_PERSON]._current()
        if not person or not self.id:
            return tasks
        return tasks.search(
            [
                ("type_id.code", "=", SAMPLE_COLLECTION_CODE),
                ("document_model", "=", MODEL_TEST_REQUEST),
                ("document_id", "=", self.id),
                ("assignee_id", "=", person.id),
                ("status", "in", ("assigned", "in_progress")),
            ],
            order="id desc",
            limit=1,
        )

    def _collection_trip_task(self):
        task = self._my_collection_task()
        if not task:
            raise UserError(self.env._("You have no collection of %s to carry out.", self.code))
        return task

    def action_open_start_collection(self):
        return self._collection_trip_task().action_open_start_collection()

    def action_start_collection(self):
        self._collection_trip_task().action_start()

    def action_open_trip_record(self):
        return self._collection_trip_task().action_open_trip_record()

    def action_open_collection_arrival(self):
        return self._collection_trip_task().action_open_arrival()

    def action_open_collection_failure(self):
        return self._collection_trip_task().action_open_collection_failure()

    def action_undo_collection_start(self):
        return self._collection_trip_task().action_undo_collection_start()

    @api.depends(
        "report_recipient_id.name",
        "report_recipient_id.phone",
        "report_recipient_id.parent_id.phone",
        "customer_id.partner_id.name",
        "customer_id.partner_id.phone",
    )
    def _compute_customer_contact_display(self):
        for request in self:
            partner = request.report_recipient_id or request.customer_id.partner_id
            phone = partner.phone or partner.parent_id.phone
            request.customer_contact_display = f"{partner.name}, {phone}" if phone else (partner.name or False)

    def action_open_collection_tasks(self):
        """Open sample collection tasks linked to this test request."""
        self.ensure_one()
        task_type = self.env[MODEL_TASK_TYPE].sudo().search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Sample Collection"),
            "res_model": MODEL_TASK,
            "view_mode": "list,form",
            "domain": [
                ("type_id", "=", task_type.id),
                ("document_model", "=", MODEL_TEST_REQUEST),
                ("document_id", "=", self.id),
            ],
            "context": {"create": False},
        }

    def _create_counter_reception_task(self):
        """Create a counter reception task for a confirmed drop-off test request and notify the role holders."""
        tasks = self.env[MODEL_TASK]
        messages = self.env[MODEL_MAIL_MESSAGE]
        for request in self.sudo():
            if tasks._system_tasks_of(request, SAMPLE_RECEPTION_ACTION):
                continue
            task = tasks._create_for_event(SAMPLE_RECEPTION_TRIGGER, document=request)
            task_type = task.type_id[:1]
            people = (
                task_type.role_id.sudo().person_ids.filtered(lambda person: bool(person.active and person.user_id))
                if task_type.route == "role"
                else task.assignee_id
            )
            messages.raise_event(
                EVENT_TEST_REQUEST_COUNTER_RECEPTION,
                request,
                f"test_request:{request.id}:counter_reception",
                lambda env, req=request: env._(
                    "Test request %(code)s of %(customer)s awaits counter sample reception.",
                    code=req.code,
                    customer=req.customer_id.name,
                ),
                subject=request.code,
                partners=people.user_id.partner_id,
            )

    def _close_counter_reception_if_done(self):
        """Close the counter reception task once no sample of the request is still expected."""
        tasks = self.env[MODEL_TASK]
        for request in self.sudo():
            if not request.sample_ids.filtered(lambda sample: sample.status == "expected"):
                tasks._close_for_document(request, SAMPLE_RECEPTION_ACTION)
