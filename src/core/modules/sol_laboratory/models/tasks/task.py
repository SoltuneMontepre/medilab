from datetime import UTC, datetime, time, timedelta
from typing import TYPE_CHECKING, Literal
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command, Domain
from odoo.tools.misc import format_datetime, format_time

from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_LOCATION,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE_BOOKING,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TESTING_METHOD_STEP,
)
from odoo.addons.sol_laboratory.constants.scheduling import (
    CALENDAR_SYNC_CONTEXT,
    CALENDAR_SYNC_TOKEN,
    PLAN_DEFERRED_CONTEXT,
    PLAN_DEFERRED_TOKEN,
)
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES, MANUAL_TRIGGER, TESTING_ACTION
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_ROLE, TASK_EDITOR_GROUPS
from odoo.addons.sol_laboratory.fields.written_text import WrittenChar, WrittenText
from odoo.addons.sol_laboratory.services.document_code import document_code
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.services.staff_language import staff_env
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from collections.abc import Callable

    from medilab_model_types import Model_medilab_task as TaskBase
else:
    TaskBase = object

TASK_ACTION_CONTEXT = "medilab_task_action"
OPEN_STATUSES = ("assigned", "in_progress")
NEXT_UP_LIMIT = 6
NOT_IN = "not in"
CLAIMABLE_LIMIT = 3
# Fields that say what a task is and which document it opens; only the system sets them.
DOCUMENT_LINK_FIELDS = {"type_id", "document_model", "document_id", "action"}
LINKED_BY_SYSTEM = "linked_by_system"
MOVED_OUT_BY = "moved_out_by_ids"


# Nhiệm Vụ
class Task(models.Model, TaskBase):
    _name = MODEL_TASK
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Task"
    _order = "deadline, id"
    _permission_actions = ("read", "create", "edit", "delete")
    # The Medilab Mobile screen that opens it.
    _mobile_screen = "task"

    if not TYPE_CHECKING:
        # The kind of task.
        type_id = fields.Many2one(MODEL_TASK_TYPE, string="Type", required=True, ondelete="restrict", index=True)
        # Short description of the work, such as "Test lead on sample PTN-0042", in each reader's language.
        name = WrittenChar(required=True, translate=True)
        # Details of the work, in each reader's language.
        note = WrittenText(translate=True)
        # Technical name of the document the task opens.
        document_model = fields.Char(string="Document Type")
        # Id of the document the task opens.
        document_id = fields.Many2oneReference(model_field="document_model", string="Document")
        # Action the task opens on the document, such as enter_result or sign.
        action = fields.Char()
        # True when the system created the task with its type and document and nobody changed them since; only such tasks
        # act on their document with full rights.
        linked_by_system = fields.Boolean(readonly=True, copy=False)
        # Department whose queue holds the task until someone is assigned.
        department_id = fields.Many2one(MODEL_DEPARTMENT, ondelete="restrict", domain=DEPARTMENT_DOMAIN)
        # Queue label shown when grouping open tasks across departments and role queues, in each reader's language.
        queue_name = fields.Char(string="Queue", compute="_compute_queue_name", store=True, translate=True)
        # Person who does the task; empty while it waits in a queue.
        assignee_id = fields.Many2one(MODEL_PERSON, string="Assignee", ondelete="restrict")
        # Person who assigned the task; the assignee themselves when they claimed it.
        assigned_by_id = fields.Many2one(MODEL_PERSON, string="Assigned By", ondelete="restrict", readonly=True)
        # Why the task was last moved to another person or department.
        reassign_reason = fields.Text(readonly=True)
        # Why the task was cancelled, such as a collection on which the customer handed nothing over.
        cancel_reason = fields.Text(readonly=True, copy=False)
        # People who moved the task to another department; they still read it, but no longer change it.
        moved_out_by_ids = fields.Many2many(
            MODEL_PERSON, "medilab_task_moved_out_by_rel", "task_id", "person_id", readonly=True, copy=False
        )
        # When the task must be done.
        deadline = fields.Datetime(index=True)
        # Planned start on the assignee's schedule.
        planned_start = fields.Datetime()
        # Planned end on the assignee's schedule.
        planned_end = fields.Datetime()
        # Open, assigned, in progress, done or cancelled.
        status = fields.Selection(
            [
                ("open", "Open"),
                ("assigned", "Assigned"),
                ("in_progress", "In progress"),
                ("done", "Done"),
                ("cancelled", "Cancelled"),
            ],
            required=True,
            default="open",
            readonly=True,
        )
        # When the task was first assigned to a person, by claiming or by an assignment.
        claimed_at = fields.Datetime(readonly=True, copy=False)
        # When the task was done.
        done_at = fields.Datetime(readonly=True)
        # Minutes from the first claim to the task being done; empty until both are known.
        duration_minutes = fields.Integer(
            string="Duration (min)", compute="_compute_duration_minutes", store=True, aggregator="avg"
        )
        # Machine bookings made for the task.
        booking_ids = fields.One2many(MODEL_MACHINE_BOOKING, "task_id", string="Bookings")
        # Steps of the testing method of a testing task's sample test; empty for any other task.
        method_step_ids = fields.Many2many(
            MODEL_TESTING_METHOD_STEP, compute="_compute_sample_test_details", string="Method Steps"
        )
        # The location a testing task's sample was taken from; empty for any other task.
        sampling_location_id = fields.Many2one(
            MODEL_LOCATION, compute="_compute_sample_test_details", string="Sampling Location"
        )
        # Where the work is done outside the laboratory, such as the address samples are collected at.
        place = fields.Char()
        # Display location of the task: the collection address when set, otherwise the sample's sampling location.
        location_display = fields.Char(string="Location", compute="_compute_location_display")
        # True when the system closes the task once its work is done, rather than the assignee.
        closed_by_system = fields.Boolean(compute="_compute_closed_by_system")
        # True when the current user is the assignee.
        is_mine = fields.Boolean(compute="_compute_is_mine", search="_search_is_mine")
        # True when the task waits in a queue the current user can claim from.
        in_my_queue = fields.Boolean(compute="_compute_in_my_queue", search="_search_in_my_queue")
        # True when the current user may change the task; one who moved it to another department only reads it.
        can_edit = fields.Boolean(compute="_compute_can_edit")
        # True when the current user may start the task: it is assigned to them and is not the testing task of an
        # outsourced sample test, whose result the subcontractor or a lab QA enters.
        can_start = fields.Boolean(compute="_compute_can_start")

    _assignee_status_idx = models.Index("(assignee_id, status)")
    _department_status_idx = models.Index("(department_id, status)")
    _document_idx = models.Index("(document_model, document_id)")
    _planned_period = models.Constraint(
        "CHECK(planned_end IS NULL OR planned_start IS NULL OR planned_end >= planned_start)",
        "A task cannot end before it starts.",
    )

    def _document_code(self):
        """A push and Medilab Mobile name a task by the code of its document; a task without one has none."""
        if not self.document_model or not self.document_id or self.document_model not in self.env:
            return ""
        return document_code(dynamic_model(self.env, self.document_model).browse(self.document_id))

    @api.depends("document_model", "document_id", "action", "type_id", "linked_by_system")
    def _compute_sample_test_details(self):
        # A person reads the tasks assigned to them or queued for their department without reading the sample
        # test, so only the hops to its method and its sample's location run as superuser; steps and locations are
        # master data every internal user reads, and nothing else of the test is returned.
        testing = self.filtered_domain(self._testing_domain())
        tests = self.env[MODEL_SAMPLE_TEST].sudo().browse(testing.mapped("document_id")).exists()
        steps_by_test = {test.id: test._steps_method().step_ids.ids for test in tests}
        location_by_test = {test.id: test.sample_id.sampling_location_id.ids for test in tests}
        steps = self.env[MODEL_TESTING_METHOD_STEP]
        locations = self.env[MODEL_LOCATION]
        for task in self:
            test_id = task.document_id if task in testing else 0
            task.method_step_ids = steps.browse(steps_by_test.get(test_id, []))
            task.sampling_location_id = locations.browse(location_by_test.get(test_id) or [])

    def _get_read_group_order(self, dict_order, groupby, aggregates):
        """Groups by completion day come newest first, whichever column the list is sorted by."""
        if groupby and groupby[0].startswith("done_at") and "done_at" not in dict_order:
            dict_order = {"done_at": "DESC", **dict_order}
        return super()._get_read_group_order(dict_order, groupby, aggregates)

    @api.depends("place", "sampling_location_id")
    def _compute_location_display(self):
        for task in self:
            task.location_display = task.place or task.sampling_location_id.display_name or False

    def _appointment_display(self):
        """Short localized interval string from planned_start/planned_end or deadline; empty when unscheduled."""
        self.ensure_one()
        start = self.planned_start or self.deadline
        if not start:
            return False
        start_text = format_datetime(self.env, start, dt_format="short")
        if self.planned_start and self.planned_end and self.planned_end > self.planned_start:
            zone = ZoneInfo(self.env.company.tz or "UTC")
            same_day = (
                self.planned_start.replace(tzinfo=UTC).astimezone(zone).date()
                == self.planned_end.replace(tzinfo=UTC).astimezone(zone).date()
            )
            end_text = (
                format_time(self.env, self.planned_end, time_format="short")
                if same_day
                else format_datetime(self.env, self.planned_end, dt_format="short")
            )
            return f"{start_text} – {end_text}"
        return start_text

    @api.model
    def _testing_domain(self):
        """Testing tasks the system opened on sample tests: only these reach their test as superuser. A task made by
        hand never counts, whatever document it names, nor does one whose type or document changed after it was
        created or that predates linked_by_system and was not verified."""
        return (
            Domain("document_model", "=", MODEL_SAMPLE_TEST)
            & Domain("action", "=", TESTING_ACTION)
            & Domain("document_id", "!=", False)
            & Domain("type_id.trigger", "!=", MANUAL_TRIGGER)
            & Domain("type_id.document_model", "=", MODEL_SAMPLE_TEST)
            & Domain("type_id.action", "=", TESTING_ACTION)
            & Domain(LINKED_BY_SYSTEM, "=", True)
        )

    @api.depends("type_id.trigger")
    def _compute_closed_by_system(self):
        for task in self:
            task.closed_by_system = task.type_id.trigger != MANUAL_TRIGGER

    @api.depends("claimed_at", "done_at")
    def _compute_duration_minutes(self):
        for task in self:
            task.duration_minutes = (
                round((task.done_at - task.claimed_at).total_seconds() / 60) if task.claimed_at and task.done_at else 0
            )

    def _compute_is_mine(self):
        person = self.env[MODEL_PERSON]._current()
        for task in self:
            task.is_mine = bool(person) and task.assignee_id == person

    def _search_is_mine(self, operator, value):
        if operator != "in" or True not in value:
            return NotImplemented
        person = self.env[MODEL_PERSON]._current()
        return Domain("assignee_id", "=", person.id) if person else Domain.FALSE

    @api.depends("department_id", "department_id.name", "type_id.route", "role_id", "role_id.name")
    def _compute_queue_name(self):
        # Written in every installed language, so each reader groups the open tasks by the queues' names in their own.
        for task in self.sudo():
            names = in_every_language(task.env, task._queue_label)
            task.update({"queue_name": names if any(names.values()) else False})

    def _queue_label(self, lang):
        """The name of the queue that holds the task, in the language: its department's, its role's or the
        administrator's; empty for a task no queue holds."""
        task = self.with_context(lang=lang)
        if task.department_id:
            return task.department_id.name or ""
        if task.type_id.route == "role" and task.role_id:
            return task.role_id.name or ""
        if task.type_id.route == "administrator":
            return task.env._("Administrator")
        return ""

    @api.depends("department_id", "assignee_id", "status", MOVED_OUT_BY)
    @api.depends_context("uid")
    def _compute_can_edit(self):
        editable = self.filtered("id")._filtered_access("write")
        for task in self:
            task.can_edit = not task.id or task in editable

    @api.depends("status", "assignee_id", "document_model", "document_id")
    @api.depends_context("uid")
    def _compute_can_start(self):
        outsourced = self._outsourced_testing_tasks()
        for task in self:
            task.can_start = task.is_mine and task.status == "assigned" and task not in outsourced

    def _outsourced_testing_tasks(self):
        """The testing tasks among these whose sample test is outsourced."""
        testing = self.filtered_domain(self._testing_domain())
        tests = self.env[MODEL_SAMPLE_TEST].sudo().browse(testing.mapped("document_id")).exists()
        outsourced = set(tests.filtered(lambda test: test.status == "outsourced").ids)
        return testing.filtered(lambda task: task.document_id in outsourced)

    def _compute_in_my_queue(self):
        person = self.env[MODEL_PERSON]._current()
        for task in self:
            task.in_my_queue = task.status == "open" and task.sudo()._claimable_by(person)

    def _search_in_my_queue(self, operator, value):
        if operator != "in" or True not in value:
            return NotImplemented
        person = self.env[MODEL_PERSON]._current()
        if not person:
            return Domain.FALSE
        department_queue = (
            Domain("department_id", "=", person.department_id.id) if person.department_id else Domain.FALSE
        )
        if any(person.sudo().user_id.has_group(group) for group in TASK_EDITOR_GROUPS):
            department_queue |= Domain("department_id", "!=", False) & self._testing_domain()
        role_queue = (
            Domain("department_id", "=", False)
            & Domain("type_id.route", "=", "role")
            & Domain("role_id", "in", person.role_ids.ids)
        )
        administrator_queue = (
            Domain("department_id", "=", False) & Domain("type_id.route", "=", "administrator")
            if self.env.ref(ADMINISTRATOR_ROLE) in person.role_ids
            else Domain.FALSE
        )
        return Domain("status", "=", "open") & (department_queue | role_queue | administrator_queue)

    @api.constrains("status", "assignee_id", "department_id", "type_id")
    def _check_queue(self):
        for task in self:
            if (
                task.status != "open"
                or task.assignee_id
                or task.department_id
                or task.type_id.route in {"role", "administrator"}
            ):
                continue
            raise ValidationError(self.env._("%s needs an assignee or a department whose queue holds it.", task.name))

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.su or not self.env.context.get("medilab_task_new_mine"):
            return values
        person = self.env[MODEL_PERSON]._current()
        general_type = self.env.ref("sol_laboratory.task_type_general", raise_if_not_found=False)
        if "type_id" in fields_list and not values.get("type_id") and general_type:
            values["type_id"] = general_type.id
        if person:
            if "assignee_id" in fields_list and not values.get("assignee_id"):
                values["assignee_id"] = person.id
            if "department_id" in fields_list and not values.get("department_id") and person.department_id:
                values["department_id"] = person.department_id.id
            if "status" in fields_list and values.get("status", "open") == "open":
                values["status"] = "assigned"
        if "deadline" in fields_list and not values.get("deadline"):
            values["deadline"] = fields.Datetime.now() + timedelta(hours=24)
        return values

    @api.model_create_multi
    def create(self, vals_list):
        task_types = self.env[MODEL_TASK_TYPE]
        person = self.env[MODEL_PERSON]._current()
        for vals in vals_list:
            task_type = task_types.browse(vals.get("type_id"))
            if not self.env.su:
                self._check_moved_out_by(vals)
                self._check_created_by_hand(task_type, vals)
            else:
                vals.setdefault(LINKED_BY_SYSTEM, True)
            vals.setdefault("document_model", task_type.document_model)
            vals.setdefault("action", task_type.action)
            if not vals.get("deadline") and task_type.deadline_hours:
                vals["deadline"] = fields.Datetime.now() + timedelta(hours=task_type.deadline_hours)
            if vals.get("assignee_id"):
                vals.setdefault("claimed_at", fields.Datetime.now())
                vals.setdefault("status", "assigned")
                if not self.env.su:
                    vals.setdefault("assigned_by_id", person.id)
        tasks = super().create(vals_list)
        tasks._sync_calendar_event()
        assigned = tasks.filtered("assignee_id")
        if assigned:
            self.env[MODEL_SAMPLE]._follow_assignment(assigned)
        # A new testing task brings work to its department's plan, unless its creator plans the department after.
        if self.env.context.get(PLAN_DEFERRED_CONTEXT) is not PLAN_DEFERRED_TOKEN:
            self.env[MODEL_MACHINE_BOOKING]._plan(tasks.sudo().filtered_domain(self._testing_domain()).department_id)
        return tasks

    def write(self, vals):
        if not self.env.su and (DOCUMENT_LINK_FIELDS | {LINKED_BY_SYSTEM}) & set(vals):
            raise UserError(self.env._("The type of a task and the document it opens cannot change."))
        if not self.env.su:
            self._check_moved_out_by(vals)
        if DOCUMENT_LINK_FIELDS & set(vals):
            # A task whose type or document changes is no longer the one the system linked, whatever the call says;
            # only a separate confirmation trusts it again.
            vals = {**vals, LINKED_BY_SYSTEM: False}
        if {"assignee_id", "department_id"} & set(vals) and not (
            self.env.su and self.env.context.get("medilab_dispatch_task_sync")
        ):
            self._check_reassign(vals)
        moved_out = self.filtered(
            lambda task: vals.get("department_id", task.department_id.id) != task.department_id.id
        )
        left = moved_out.sudo().department_id
        result = super().write(vals)
        if vals.get("assignee_id"):
            self.filtered(lambda task: not task.claimed_at).sudo().claimed_at = fields.Datetime.now()
        person = self.env[MODEL_PERSON]._current()
        if moved_out and person and not self.env.su:
            # Full rights: the person no longer changes a task that waits in another department's queue.
            moved_out.sudo()[MOVED_OUT_BY] = [Command.link(persisted_id(person))]
        if "assignee_id" in vals:
            self.env[MODEL_SAMPLE_TEST]._follow_assignment(self)
            self.env[MODEL_MACHINE_BOOKING]._follow_assignment(self)
            self.env[MODEL_SAMPLE]._follow_assignment(self)
            self.env[MODEL_SUBCONTRACT_DISPATCH]._follow_assignment(self)
        if moved_out:
            # The departments the tasks moved between plan without and with them.
            self.env[MODEL_MACHINE_BOOKING]._plan(left | moved_out.sudo().department_id)
        if self.env.context.get(CALENDAR_SYNC_CONTEXT) is not CALENDAR_SYNC_TOKEN and {
            "planned_start",
            "planned_end",
            "assignee_id",
            "name",
            "place",
            "note",
            "status",
        } & set(vals):
            self._sync_calendar_event()
        return result

    def _check_moved_out_by(self, vals):
        # Read access follows this relation, so only a move records it.
        if MOVED_OUT_BY in vals:
            raise UserError(self.env._("Only the system records who moved a task to another department."))

    def _check_created_by_hand(self, task_type, vals):
        if task_type.trigger != MANUAL_TRIGGER:
            raise UserError(self.env._("Tasks of %s are created by the system.", task_type.name))
        if not vals.get("assignee_id") or not vals.get("deadline"):
            raise UserError(self.env._("A task created by hand needs an assignee and a deadline."))
        # Only the system links a document, so a task never opens a document its creator could not.
        if (
            vals.get("document_id")
            or vals.get(LINKED_BY_SYSTEM)
            or any(vals.get(name) not in (None, False, task_type[name]) for name in ("document_model", "action"))
        ):
            raise UserError(self.env._("A task created by hand opens no document."))
        assignee = self.env[MODEL_PERSON].browse(vals["assignee_id"]).sudo()
        if vals.get("department_id") and assignee.department_id.id != vals["department_id"]:
            raise UserError(self.env._("%s is not in the task's department.", assignee.name))

    def _check_reassign(self, vals):
        for task in self:
            if task.status in FINAL_STATUSES:
                raise UserError(self.env._("%s is finished and cannot be assigned again.", task.name))

    def _claimable_by(self, person):
        self.ensure_one()
        if not person:
            return False
        if self.department_id:
            user = person.sudo().user_id
            return self.department_id == person.department_id or (
                bool(user)
                and bool(self.filtered_domain(self._testing_domain()))
                and any(user.has_group(group) for group in TASK_EDITOR_GROUPS)
            )
        if self.type_id.route == "role":
            return self.role_id in person.role_ids
        return self.type_id.route == "administrator" and self.env.ref(ADMINISTRATOR_ROLE) in person.role_ids

    def action_claim(self):
        person = self.env[MODEL_PERSON]._current()
        tasks = self.sudo()
        locked = tasks.try_lock_for_update()
        for task in tasks:
            if task not in locked or task.assignee_id or task.status != "open":
                raise UserError(self.env._("%s is already claimed.", task.name))
            if not task._claimable_by(person):
                raise UserError(self.env._("%s waits in a queue you do not belong to.", task.name))
        tasks.write(
            {
                "assignee_id": person.id,
                "assigned_by_id": person.id,
                "status": "assigned",
                "reassign_reason": False,
                "claimed_at": fields.Datetime.now(),
            }
        )
        return self._claimed_action()

    def action_start(self):
        tasks = self._own_tasks()
        if any(task.status != "assigned" for task in tasks):
            raise UserError(self.env._("Only an assigned task can be started."))
        if outsourced := tasks._outsourced_testing_tasks():
            raise UserError(
                self.env._(
                    "%s is the testing task of an outsourced sample test: its subcontractor or a lab QA enters "
                    "the result.",
                    outsourced[0].name,
                )
            )
        tasks.write({"status": "in_progress"})

    def action_done(self):
        tasks = self._own_tasks()
        for task in tasks:
            if task.closed_by_system:
                raise UserError(self.env._("%s is done by the system once its work is done.", task.name))
            if task.status not in ("assigned", "in_progress"):
                raise UserError(self.env._("%s is not open.", task.name))
        tasks.write({"status": "done", "done_at": fields.Datetime.now()})

    def action_cancel(self):
        for task in self:
            if task.closed_by_system:
                raise UserError(self.env._("%s is cancelled by the system when its work is cancelled.", task.name))
            if task.status in FINAL_STATUSES:
                raise UserError(self.env._("%s is already finished.", task.name))
        self.write({"status": "cancelled"})

    def _sync_calendar_event(self):
        """Keep one calendar event on a planned task. The event has no alarm, so Odoo does not also remind."""
        if self.env.context.get(CALENDAR_SYNC_CONTEXT) is CALENDAR_SYNC_TOKEN:
            return
        events = self.env["calendar.event"].sudo()
        for task in self:
            event = events.search([("medilab_task_id", "=", task.id)], limit=1)
            user = task.assignee_id.sudo().user_id
            # A testing task planned by its bookings shows on the calendar through the bookings' events.
            planned_by_bookings = task.sudo().booking_ids.calendar_event_id
            if task.status in FINAL_STATUSES or not task.planned_start or not user or planned_by_bookings:
                if event:
                    event.with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN}).unlink()
                continue
            stop = task.planned_end or task.planned_start + timedelta(hours=1)
            # The note is the assignee's, in their language; the title reads in each reader's.
            own = task.with_env(staff_env(task.env, user))
            values = {
                "name": in_every_language(self.env, lambda lang, task=task: task.with_context(lang=lang).name or ""),
                "description": own.note or False,
                "start": task.planned_start,
                "stop": stop,
                "user_id": user.id,
                "partner_ids": [Command.set([persisted_id(user.partner_id)])],
                "alarm_ids": [Command.clear()],
                "location": task.location_display,
                "res_model_id": self.env["ir.model"]._get_id(task.document_model) if task.document_model else False,
                "res_id": task.document_id or False,
            }
            if event:
                event.with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN}).write(values)
            else:
                events.with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN}).create(
                    {**values, "medilab_task_id": task.id}
                )

    def action_assign_sample(self):
        """Open the assign wizard on every unfinished testing task of the task's sample in its department."""
        self.ensure_one()
        testing = self._testing_domain()
        sample = self.env[MODEL_SAMPLE_TEST].sudo().browse(self.filtered_domain(testing).document_id).sample_id
        tasks = self.search(
            testing
            & Domain("document_id", "in", sample.test_ids.ids)
            & Domain("department_id", "=", self.department_id.id)
            & Domain("status", NOT_IN, FINAL_STATUSES)
        )
        action = self.env["ir.actions.actions"]._for_xml_id("sol_laboratory.action_medilab_task_reassign")
        action["context"] = {"active_ids": (tasks or self).ids}
        return action

    def action_open_document(self):
        self.ensure_one()
        if not self.document_model or not self.document_id or self.document_model not in self.env:
            return self._get_records_action()
        document = dynamic_model(self.env, self.document_model).browse(self.document_id)
        get_action: Callable[[str | Literal[False]], dict[str, object]] | None = getattr(
            document, "_get_task_action", None
        )
        if callable(get_action):
            return get_action(self.action)
        return document._get_records_action(context={TASK_ACTION_CONTEXT: self.action})

    def _own_tasks(self):
        person = self.env[MODEL_PERSON]._current()
        others = self.filtered(lambda task: not person or task.assignee_id != person)
        if others:
            raise UserError(self.env._("Only the assignee of %s can do this.", others[0].name))
        return self.sudo()

    @api.model
    def _create_for_event(self, trigger, document=None, **values):
        """Create a task of each task type the trigger creates.

        Features call this when their event happens. values may give department, assignee, role, deadline,
        planned_start, planned_end, name and note; department, assignee and role are records, used when the type's
        route asks for them, the role in place of the type's own.
        A name or note the system writes is given in every language. Returns the tasks created.
        """
        department = values.pop("department", None)
        assignee = values.pop("assignee", None)
        role = values.pop("role", None)
        task_types = self.env[MODEL_TASK_TYPE].sudo().search([("trigger", "=", trigger)])
        person_env = self.env[MODEL_PERSON].sudo()
        vals_list = []
        for task_type in task_types:
            task_role = (role or task_type.role_id) if task_type.route == "role" else None
            sole_assignee = False
            if task_role and task_role.code == "lab_head":
                holders = person_env.search([("role_ids", "in", task_role.ids), ("active", "=", True)], limit=2)
                if len(holders) == 1:
                    sole_assignee = holders.id
            vals_list.append(
                {
                    "type_id": task_type.id,
                    "name": in_every_language(
                        self.env,
                        lambda lang, task_type=task_type: (
                            f"{task_type.with_context(lang=lang).name}: {document.with_context(lang=lang).display_name}"
                            if document
                            else task_type.with_context(lang=lang).name or ""
                        ),
                    ),
                    "document_model": document._name if document else task_type.document_model,
                    "document_id": document.id if document else False,
                    "department_id": department.id if department and task_type.route == "department" else False,
                    "assignee_id": (
                        assignee.id
                        if assignee and task_type.route == "person"
                        else sole_assignee
                    ),
                    **({"role_id": role.id} if role and task_type.route == "role" else {}),
                    **values,
                }
            )
        return self.sudo().create(vals_list)

    @api.model
    def _close_for_document(self, document, action=None):
        """Mark done the tasks the system created for the document, or only those of one action. A task nobody had
        claimed goes to the person whose action finished it, when they could have claimed it, so it moves to their
        finished tasks."""
        tasks = self._system_tasks_of(document, action)
        done = {"status": "done", "done_at": fields.Datetime.now()}
        person = self.env[MODEL_PERSON]._current()
        unclaimed = tasks.filtered(lambda task: not task.assignee_id and task._claimable_by(person))
        unclaimed.write({**done, "assignee_id": person.id, "assigned_by_id": person.id})
        (tasks - unclaimed).write(done)

    @api.model
    def _hand_to_actor(self, document, action=None):
        """Give the open tasks the system created for the document that nobody claimed to the person whose action took
        them on, when they could have claimed them, so they wait in that person's to-do list."""
        person = self.env[MODEL_PERSON]._current()
        tasks = self._system_tasks_of(document, action)
        tasks.filtered(lambda task: not task.assignee_id and task._claimable_by(person)).write(
            {"assignee_id": person.id, "assigned_by_id": person.id}
        )

    @api.model
    def _cancel_for_document(self, document, action=None):
        """Cancel the tasks the system created for the document, when its work is cancelled."""
        self._system_tasks_of(document, action).write({"status": "cancelled"})

    @api.model
    def _system_tasks_of(self, document, action):
        return self.sudo().search(
            self._system_tasks_domain(document._name, action) & Domain("document_id", "in", document.ids)
        )

    @api.model
    def _system_tasks_domain(self, document_model, action):
        """The open tasks the system created and linked for documents of the model, of the action when one is given."""
        domain = (
            Domain("document_model", "=", document_model)
            & Domain("status", NOT_IN, FINAL_STATUSES)
            & Domain("type_id.trigger", "!=", MANUAL_TRIGGER)
            & Domain(LINKED_BY_SYSTEM, "=", True)
        )
        if action:
            domain &= Domain("action", "=", action)
        return domain

    def _in_use_domain(self):
        return Domain("status", NOT_IN, FINAL_STATUSES)

    @api.model
    def get_dashboard_data(self):
        """The current person's day: open tasks, today's plan, finished work and the tasks they can claim."""
        now = fields.Datetime.now()
        day_start, day_end = self._today_bounds()
        mine = Domain("is_mine", "=", True)
        open_tasks = self.search(mine & Domain("status", "in", OPEN_STATUSES))
        overdue = open_tasks.filtered(lambda task: task.deadline and task.deadline < now)
        planned_today = self.search(
            mine
            & Domain("status", "!=", "cancelled")
            & Domain("planned_start", "<", day_end)
            & Domain("planned_end", ">", day_start),
            order="planned_start",
        )
        finished = mine & Domain("status", "=", "done")
        claimable = Domain("in_my_queue", "=", True)
        return {
            "person": self.env[MODEL_PERSON]._current().name or self.env.user.name,
            "day_start": fields.Datetime.to_string(day_start),
            "day_end": fields.Datetime.to_string(day_end),
            "open_count": len(open_tasks),
            "overdue_count": len(overdue),
            "due_today_count": len(open_tasks.filtered(lambda t: t.deadline and day_start <= t.deadline < day_end)),
            "next_up": (overdue + (open_tasks - overdue))[:NEXT_UP_LIMIT]._dashboard_values(),
            "planned_today": planned_today._dashboard_values(),
            "finished_count": self.search_count(finished),
            "finished_week_count": self.search_count(finished & Domain("done_at", ">=", day_start - timedelta(days=6))),
            "claimable_count": self.search_count(claimable),
            "claimable": self.search(claimable, limit=CLAIMABLE_LIMIT)._dashboard_values(),
            "unfinished_count": self.search_count(Domain("status", NOT_IN, FINAL_STATUSES)),
        }

    @api.model
    def _today_bounds(self):
        # The person's day in their own time zone, else the company's.
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        today = fields.Date.context_today(self.with_context(tz=tz_name))
        start = datetime.combine(today, time.min, tzinfo=ZoneInfo(tz_name)).astimezone(UTC).replace(tzinfo=None)
        return start, start + timedelta(days=1)

    def _dashboard_values(self):
        return [
            {
                "id": task.id,
                "name": task.name,
                "status": task.status,
                "deadline": fields.Datetime.to_string(task.deadline),
                "planned_start": fields.Datetime.to_string(task.planned_start),
                "planned_end": fields.Datetime.to_string(task.planned_end),
                "closed_by_system": task.closed_by_system,
                "has_document": bool(task.document_id),
                "department": task.sudo().department_id.display_name or "",
                "location": task.place or task.sampling_location_id.display_name or "",
            }
            for task in self
        ]
