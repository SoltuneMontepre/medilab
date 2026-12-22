from typing import TYPE_CHECKING, Any

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE_BOOKING,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
    MODEL_TASK,
    MODEL_TASK_REASSIGN,
    MODEL_TEST_PARAMETER,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_ids

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task_reassign as TaskReassignBase
    from medilab_model_types import Model_medilab_task_reassign_line as TaskReassignLineBase
else:
    TaskReassignBase = object
    TaskReassignLineBase = object


# Assigns tasks to a person or moves them to another department's queue, with the reason for a move.
class TaskReassign(models.TransientModel, TaskReassignBase):
    _name = MODEL_TASK_REASSIGN
    _description = "Assign Tasks"

    if not TYPE_CHECKING:
        # The tasks to assign or move.
        task_ids = fields.Many2many(MODEL_TASK, string="Tasks", required=True)
        # One editable row per task so each task can go to a different assignee.
        line_ids = fields.One2many(
            "medilab.task.reassign.line",
            "wizard_id",
            string="Tasks",
            compute="_compute_line_ids",
            store=True,
            readonly=False,
            precompute=True,
        )
        # Department whose queue holds the tasks.
        department_id = fields.Many2one(MODEL_DEPARTMENT, domain=DEPARTMENT_DOMAIN)
        # True when a task is a testing task, so the tasks stay in the department of its way of testing.
        department_fixed = fields.Boolean(compute="_compute_fixed_department")
        # The department of the way of testing of every testing task among the tasks; empty when they differ.
        fixed_department_id = fields.Many2one(MODEL_DEPARTMENT, compute="_compute_fixed_department")
        # Person who does the tasks; empty to leave them in the department's queue.
        assignee_id = fields.Many2one(MODEL_PERSON, string="Assignee")
        # Why the tasks move to another person or department.
        reason = fields.Text()
        # True when a task moves away from its person or department, so a reason is needed.
        reason_required = fields.Boolean(compute="_compute_reason_required")
        # True when a task is a testing task, so only people authorized to test its parameter are offered.
        authorization_required = fields.Boolean(compute="_compute_authorized_person_ids")
        # People authorized to test the parameters of every testing task among the tasks.
        authorized_person_ids = fields.Many2many(MODEL_PERSON, compute="_compute_authorized_person_ids")
        # Authorized testers with their current workload and next free time from scheduled bookings.
        candidate_ids = fields.One2many(
            "medilab.task.reassign.candidate",
            "wizard_id",
            string="Availability",
            compute="_compute_candidate_ids",
        )
        # True when at least one eligible testing task is selected and may be outsourced from here.
        can_outsource = fields.Boolean(compute="_compute_can_outsource")
        # Number of eligible testing tasks in this dialog.
        outsourceable_count = fields.Integer(compute="_compute_can_outsource")
        # True when more than one task is selected (used to explain why Outsource is disabled).
        multiple_tasks = fields.Boolean(compute="_compute_can_outsource")
        # True when every task row in the dialog has an assignee selected.
        all_assigned = fields.Boolean(compute="_compute_all_assigned")
        # Warning when a selected tester's schedule is packed before a task's deadline.
        schedule_warning = fields.Char(compute="_compute_schedule_warning")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        tasks = self.env[MODEL_TASK].browse(self.env.context.get("active_ids", []))
        values["task_ids"] = [fields.Command.set(persisted_ids(tasks))]
        way_departments = tasks._way_departments()
        if way_departments:
            values["department_id"] = way_departments.id if len(way_departments) == 1 else False
        elif len(tasks.department_id) == 1:
            values["department_id"] = tasks.department_id.id
        if len(tasks.assignee_id) == 1 and all(tasks.mapped("assignee_id")):
            values["assignee_id"] = tasks.assignee_id.id
        return values

    @api.depends("task_ids", "department_id", "assignee_id")
    def _compute_reason_required(self):
        for wizard in self:
            wizard.reason_required = any(
                task.department_id != wizard.department_id
                or (task.assignee_id and task.assignee_id != wizard.assignee_id)
                for task in wizard.task_ids
            )

    @api.depends("task_ids")
    def _compute_authorized_person_ids(self):
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION].sudo()
        # As superuser: the people offered are read by the dialog's domain, not shown.
        for wizard in self.sudo():
            parameters = self.env[MODEL_TEST_PARAMETER].union(task._parameter() for task in wizard.task_ids)
            wizard.authorization_required = bool(parameters)
            candidates = authorizations.search([("parameter_id", "in", parameters.ids)]).person_id
            wizard.authorized_person_ids = candidates.filtered(
                lambda person, parameters=parameters: authorizations._authorized(person, parameters)
            )

    @api.depends("task_ids")
    def _compute_can_outsource(self):
        for wizard in self:
            tests = wizard.task_ids.mapped("sample_test_id").filtered("can_outsource")
            wizard.multiple_tasks = len(wizard.task_ids) > 1
            wizard.outsourceable_count = len(tests)
            wizard.can_outsource = bool(tests)

    @api.depends("task_ids", "department_id", "authorized_person_ids")
    def _compute_candidate_ids(self):
        now = fields.Datetime.now()
        tasks_env = self.env[MODEL_TASK].sudo()
        bookings_env = self.env[MODEL_MACHINE_BOOKING].sudo()
        for wizard in self:
            if not wizard.authorization_required or not wizard.department_id:
                wizard.candidate_ids = [Command.clear()]
                continue
            people = wizard.authorized_person_ids.sudo().filtered(
                lambda person, dept=wizard.department_id: person.department_id == dept
            )
            lines = [Command.clear()]
            for person in people.sorted("name"):
                origin = person._origin or person
                open_count = tasks_env.search_count(
                    [("assignee_id", "=", origin.id), ("status", "in", ("assigned", "in_progress"))]
                )
                upcoming = bookings_env.search(
                    [
                        ("person_id", "=", origin.id),
                        ("status", "in", ("proposed", "scheduled")),
                        ("ends_at", ">", now),
                    ],
                    order="ends_at desc",
                )
                next_free = upcoming[:1].ends_at if upcoming else now
                lines.append(
                    Command.create(
                        {
                            "person_id": origin.id,
                            "open_task_count": open_count,
                            "booking_count": len(upcoming),
                            "next_free_at": next_free,
                            "availability": "busy" if upcoming else "free",
                        }
                    )
                )
            wizard.candidate_ids = lines

    def action_open_outsource(self):
        """Open the Outsource wizard for all eligible testing tasks selected in this dialog."""
        self.ensure_one()
        tests = self.task_ids.mapped("sample_test_id").filtered("can_outsource")
        if not tests:
            return False
        if len(tests) == 1:
            return tests.action_open_outsource()
        action = self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_sample_test_outsource")
        action["context"] = {
            "default_sample_test_id": tests[0].id,
            "default_extra_sample_test_ids": [Command.set(tests[1:].ids)],
        }
        return action

    def _selected_assignees(self):
        """All distinct persisted people chosen on rows or the bulk Assignee field."""
        self.ensure_one()
        people = self.env[MODEL_PERSON]
        for line in self.line_ids:
            if line.assignee_id:
                people |= line.assignee_id._origin or line.assignee_id
        if self.assignee_id:
            people |= self.assignee_id._origin or self.assignee_id
        return people

    @api.depends("line_ids.assignee_id", "assignee_id")
    def _compute_all_assigned(self):
        for wizard in self:
            if wizard.line_ids:
                wizard.all_assigned = all(line.assignee_id for line in wizard.line_ids)
            else:
                wizard.all_assigned = bool(wizard.assignee_id)

    @api.depends("line_ids.assignee_id", "assignee_id")
    def _compute_schedule_warning(self):
        now = fields.Datetime.now()
        bookings_env = self.env[MODEL_MACHINE_BOOKING].sudo()
        tasks_env = self.env[MODEL_TASK].sudo()
        for wizard in self:
            warnings = []
            seen = set()
            pairs = [
                (line.assignee_id._origin or line.assignee_id, line.task_id._origin or line.task_id)
                for line in wizard.line_ids
                if line.assignee_id
            ]
            if not pairs and wizard.assignee_id:
                person = wizard.assignee_id._origin or wizard.assignee_id
                pairs = [(person, task._origin or task) for task in wizard.task_ids]
            for person, task in pairs:
                if person.id in seen:
                    continue
                seen.add(person.id)
                upcoming = bookings_env.search(
                    [
                        ("person_id", "=", person.id),
                        ("status", "in", ("proposed", "scheduled")),
                        ("ends_at", ">", now),
                    ],
                    order="ends_at desc",
                )
                ends_at = upcoming[:1].ends_at
                packed = bool(ends_at and task.deadline and ends_at > task.deadline)
                open_count = tasks_env.search_count(
                    [("assignee_id", "=", person.id), ("status", "in", ("assigned", "in_progress"))]
                )
                if packed:
                    warnings.append(
                        self.env._(
                            "%(person)s has %(bookings)s scheduled booking(s) running past the deadline.",
                            person=person.name,
                            bookings=len(upcoming),
                        )
                    )
                elif open_count >= 10:
                    warnings.append(
                        self.env._(
                            "%(person)s currently has %(count)s open task(s).",
                            person=person.name,
                            count=open_count,
                        )
                    )
            wizard.schedule_warning = " ".join(warnings) if warnings else False

    def action_view_schedule(self):
        """Open the machine bookings / schedule of the selected tester(s)."""
        self.ensure_one()
        people = self._selected_assignees()
        domain = [("person_id", "in", people.ids)] if people else []
        if self.department_id and not people:
            domain = [("person_id.department_id", "=", (self.department_id._origin or self.department_id).id)]
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Tester Schedule"),
            "res_model": MODEL_MACHINE_BOOKING,
            "view_mode": "calendar,list,form",
            "domain": domain,
            "target": "current",
        }

    @api.depends("task_ids")
    def _compute_fixed_department(self):
        for wizard in self:
            departments = wizard.task_ids._way_departments()
            wizard.department_fixed = bool(departments)
            wizard.fixed_department_id = departments if len(departments) == 1 else False

    @api.depends("task_ids")
    def _compute_line_ids(self):
        for wizard in self:
            lines = [Command.clear()]
            for task in wizard.task_ids:
                origin = task._origin or task
                lines.append(
                    Command.create(
                        {
                            "task_id": origin.id,
                            "assignee_id": origin.assignee_id.id or False,
                        }
                    )
                )
            wizard.line_ids = lines

    @api.onchange("department_id")
    def _onchange_department_id(self):
        if not self.department_id:
            return
        if self.assignee_id and self.assignee_id.department_id != self.department_id:
            self.assignee_id = False
        # A task moving to another department leaves the person of its row who is not of that department.
        self.line_ids.filtered(
            lambda line: (
                line.task_id.department_id != self.department_id
                and line.assignee_id.department_id != self.department_id
            )
        ).assignee_id = False

    @api.onchange("assignee_id")
    def _onchange_assignee_id(self):
        # Opening the dialog runs this too: without a person for all tasks, each row keeps its own.
        if self.assignee_id:
            self.line_ids.assignee_id = self.assignee_id

    def _check_fixed_department(self):
        if not self.department_fixed:
            return
        if not self.fixed_department_id:
            raise ValidationError(self.env._("Assign testing tasks of different departments separately."))
        if self.department_id != self.fixed_department_id:
            raise ValidationError(
                self.env._(
                    "These testing tasks stay in %s, which tests them.",
                    self.fixed_department_id.name,
                )
            )

    def action_confirm(self):
        self.ensure_one()
        self._check_fixed_department()
        current_person = self.env[MODEL_PERSON]._current()
        changed_lines = self.line_ids.filtered(
            lambda line: line.assignee_id != (line.task_id._origin or line.task_id).assignee_id
        )
        # The dialog's rows say who takes each task, also when none changed; other callers may give only one assignee.
        by_row = changed_lines or self.env.context.get("assign_by_row")
        if (
            self.line_ids
            and by_row
            and (not self.assignee_id or any(line.assignee_id != self.assignee_id for line in self.line_ids))
        ):
            moved = 0
            for line in self.line_ids:
                task = line.task_id._origin or line.task_id
                target_assignee = line.assignee_id
                # A row left as it is keeps its person, such as the Lab Head who claimed it from another department.
                if task.assignee_id == target_assignee and task.department_id == self.department_id:
                    continue
                if target_assignee and self.department_id and target_assignee.department_id != self.department_id:
                    raise ValidationError(
                        self.env._(
                            "%(person)s is not in %(department)s.",
                            person=target_assignee.name,
                            department=self.department_id.name,
                        )
                    )
                task.write(
                    {
                        "department_id": self.department_id.id,
                        "assignee_id": target_assignee.id,
                        "assigned_by_id": current_person.id if target_assignee else False,
                        "status": "assigned" if target_assignee else "open",
                        "reassign_reason": self.reason or False,
                    }
                )
                moved += 1
            message = self.env._("%(count)s task(s) updated.", count=moved)
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "success",
                    "message": message,
                    "next": {"type": "ir.actions.act_window_close"},
                },
            }
        if self.assignee_id and self.department_id and self.assignee_id.department_id != self.department_id:
            raise ValidationError(
                self.env._(
                    "%(person)s is not in %(department)s.",
                    person=self.assignee_id.name,
                    department=self.department_id.name,
                )
            )
        vals = {
            "department_id": self.department_id.id,
            "assignee_id": self.assignee_id.id,
            "assigned_by_id": current_person.id if self.assignee_id else False,
            "status": "assigned" if self.assignee_id else "open",
        }
        vals["reassign_reason"] = self.reason or False
        self.task_ids.filtered(
            lambda task: task.assignee_id != self.assignee_id or task.department_id != self.department_id
        ).write(vals)
        holder = self.assignee_id.name or self.department_id.name or ""
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": (
                    self.env._("%(task)s goes to %(holder)s.", task=self.task_ids.display_name, holder=holder)
                    if len(self.task_ids) == 1
                    else self.env._("%(count)s tasks go to %(holder)s.", count=len(self.task_ids), holder=holder)
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }


# Dòng Giao Việc: one task row with its own assignee selector inside the assignment dialog.
class TaskReassignLine(models.TransientModel, TaskReassignLineBase):
    _name = "medilab.task.reassign.line"
    _description = "Task Assignment Line"

    if not TYPE_CHECKING:
        # The assignment dialog owning this line.
        wizard_id = fields.Many2one(MODEL_TASK_REASSIGN, required=True, ondelete="cascade")
        # The task being assigned.
        task_id = fields.Many2one(MODEL_TASK, string="Task", required=True, ondelete="cascade")
        # Compact task code.
        task_code = fields.Char(related="task_id.task_code", readonly=True)
        # Task title, without the code the Related Record column shows.
        name = fields.Char(string="Name", related="task_id.display_title", readonly=True)
        # Related record code (sample, request, etc.).
        document_ref_code = fields.Char(related="task_id.document_ref_code", readonly=True)
        # Current department of the task.
        department_id = fields.Many2one(related="task_id.department_id", readonly=True)
        # Current status of the task.
        status = fields.Selection(related="task_id.status", readonly=True)
        # Person assigned to this specific task (empty = return to queue).
        assignee_id = fields.Many2one(MODEL_PERSON, string="Assignee")
        # Related sample test when this row is a testing task.
        sample_test_id = fields.Many2one(related="task_id.sample_test_id", readonly=True)
        # True when this row's testing task may be outsourced now.
        can_outsource = fields.Boolean(compute="_compute_can_outsource")
        # True when the row is a testing task, so only people authorized to test its parameter are offered.
        authorization_required = fields.Boolean(compute="_compute_authorized_person_ids")
        # People authorized to test the parameter of this row's testing task.
        authorized_person_ids = fields.Many2many(MODEL_PERSON, compute="_compute_authorized_person_ids")
        # Badge label showing whether this testing task is outsourceable.
        outsource_state = fields.Selection(
            [("eligible", "Outsourceable"), ("in_house", "In-house")],
            compute="_compute_can_outsource",
            string="Outsourcing",
        )

    @api.depends("task_id")
    def _compute_authorized_person_ids(self):
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION].sudo()
        # As superuser: the people offered are read by the row's domain, not shown.
        for line in self.sudo():
            task = line.task_id._origin or line.task_id
            parameter = task._parameter() if task else self.env[MODEL_TEST_PARAMETER]
            line.authorization_required = bool(parameter)
            line.authorized_person_ids = authorizations.search([("parameter_id", "in", parameter.ids)]).person_id

    @api.depends("task_id", "task_id.sample_test_id")
    def _compute_can_outsource(self):
        for line in self:
            task = line.task_id._origin or line.task_id
            test: Any = getattr(task, "sample_test_id", None)
            eligible = bool(test and test.can_outsource)
            line.can_outsource = eligible
            if eligible:
                line.outsource_state = "eligible"
            else:
                line.outsource_state = "in_house" if test else False

    def action_open_outsource(self):
        """Open the Outsource wizard for this specific row's testing task."""
        self.ensure_one()
        task = self.task_id._origin or self.task_id
        test: Any = getattr(task, "sample_test_id", None)
        return test.action_open_outsource()


# Khả Năng Nhận Việc: scheduler-backed workload and next free time of an authorized tester.
class TaskReassignCandidate(models.TransientModel):
    _name = "medilab.task.reassign.candidate"
    _description = "Tester Availability"

    # The assignment dialog owning this row.
    wizard_id = fields.Many2one(MODEL_TASK_REASSIGN, required=True, ondelete="cascade")
    # The authorized tester in the task's department.
    person_id = fields.Many2one(MODEL_PERSON, string="Tester", readonly=True)
    # Number of assigned or in-progress tasks currently held by the tester.
    open_task_count = fields.Integer(string="Open Tasks", readonly=True)
    # Number of active proposed or scheduled machine bookings ending after now.
    booking_count = fields.Integer(string="Scheduled Bookings", readonly=True)
    # Earliest time after the tester's currently scheduled bookings end (or now if none).
    next_free_at = fields.Datetime(string="Next Free", readonly=True)
    # Quick availability indicator derived from active bookings.
    availability = fields.Selection([("free", "Free"), ("busy", "Busy")], string="Status", readonly=True)
