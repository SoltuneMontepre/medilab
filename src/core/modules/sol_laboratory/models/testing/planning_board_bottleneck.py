from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import UserError
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_OVERTIME,
    MODEL_PERSON,
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE_TEST,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_planning_board as PlanningBoardBottleneckBase
else:
    PlanningBoardBottleneckBase = object

OPEN_BOOKING_STATUSES = ("proposed", "scheduled", "in_progress")
# The ways out that relieve the bottleneck of a test the schedule cannot finish in time.
BOTTLENECK_WAYS = ("overtime", "add_machine", "preempt")
MACHINE_ACTION = "sol_laboratory.action_medilab_machine"
# The dialog in which the Lab Head gives an urgent test the slot of a lower-priority booking.
PREEMPT_MODEL = "medilab.machine.booking.preempt"
# The bottlenecks of a full schedule, which planned OverTime or a lower-priority booking given up can relieve.
FULL_SCHEDULE = ("tester_hours_full", "machine_capacity_full", "room_unavailable")


# Bảng Lập Kế Hoạch: the ways out of a full schedule, by what keeps the test from finishing in time.
class PlanningBoardBottleneck(models.AbstractModel, PlanningBoardBottleneckBase):
    _inherit = MODEL_PLANNING_BOARD

    def _queue_row(self, test, task, people, machines_of, now):
        row = super()._queue_row(test, task, people, machines_of, now)
        row["bottleneck"] = test.schedule_bottleneck if row["attention"] else False
        return row

    def _ways_out(self, test, booking):
        """Also OverTime for a full schedule whatever the test's tester, another machine for its method when its
        machines are full or unfit, and for the Lab Head, the slot of a lower-priority booking for urgent work."""
        ways = super()._ways_out(test, booking)
        if booking.status in ("scheduled", "in_progress"):
            return ways
        bottleneck = test.sudo().schedule_bottleneck
        if (
            "overtime" not in ways
            and bottleneck in FULL_SCHEDULE
            and self.env[MODEL_OVERTIME]._has_permission("create")
            and self._overtime_person(test, booking)
        ):
            ways.append("overtime")
        if bottleneck in ("no_usable_machine", "machine_capacity_full") and self._may_add_machine():
            ways.append("add_machine")
        if test.priority == "urgent" and bottleneck in FULL_SCHEDULE and self._is_lab_head():
            ways.append("preempt")
        return ways

    def _is_lab_head(self):
        return "all" in self.env[MODEL_MACHINE_BOOKING]._user_scopes("edit")

    def _may_add_machine(self):
        machines = self.env[MODEL_MACHINE]
        return machines._has_permission("create") or (self._is_lab_head() and machines.has_access("read"))

    def _overtime_person(self, test, booking):
        """Whom OverTime is planned for: the test's tester, or the tester the plan holds for it, or else the first
        person of the department authorized for its parameter."""
        test = test.sudo()
        if test.tester_id:
            return test.tester_id
        if booking.held_person_id:
            return booking.held_person_id
        department = test._testing_department()
        people = self.env[MODEL_MACHINE_BOOKING]._authorized_people(department, test)
        return people.get(test.parameter_id.id, self.env[MODEL_PERSON])[:1]

    @api.model
    def action_way_out(self, test_id, way):
        if way not in BOTTLENECK_WAYS:
            return super().action_way_out(test_id, way)
        test = self.env[MODEL_SAMPLE_TEST].browse(int(test_id))
        if test.sudo()._testing_department() not in self._planning_departments():
            raise UserError(self.env._("This test is not in a department you plan."))
        booking = (
            test.sudo()
            .booking_ids.filtered(lambda item: item.status in OPEN_BOOKING_STATUSES)
            .sorted(lambda item: OPEN_BOOKING_STATUSES.index(item.status), reverse=True)[:1]
        )
        if way not in self._ways_out(test.sudo(), booking):
            raise UserError(self.env._("This way out is not open for %s any more.", test.display_name))
        if way == "overtime":
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Plan OverTime"),
                "res_model": MODEL_OVERTIME,
                "views": [(False, "form")],
                "target": "new",
                "context": {"default_person_id": self._overtime_person(test, booking).id},
            }
        if way == "preempt":
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Preempt Lower-Priority Booking"),
                "res_model": PREEMPT_MODEL,
                "view_mode": "form",
                "views": [(False, "form")],
                "target": "new",
                "context": {"default_priority_test_id": test.id},
            }
        return self._add_machine_action(test.sudo(), booking)

    def _add_machine_action(self, test, booking):
        """The machines of the test's testing methods, where the user records a calibration or adds a machine. A new
        machine comes linked to the method, when the test has one, for the time a booking of it takes on its machines."""
        methods = booking.method_id or (
            self.env[MODEL_MACHINE_BOOKING]._slot_ways(test, test._testing_department()).method_id
        )
        action = self.env["ir.actions.act_window"]._for_xml_id(MACHINE_ACTION)
        action["name"] = action["display_name"] = self.env._(
            "Machines for %s", ", ".join(methods.mapped("display_name"))
        )
        action["domain"] = [("method_ids.method_id", "in", methods.ids)]
        action["context"] = {}
        if len(methods) == 1:
            line = {"method_id": methods.id}
            link = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "=", methods.id)], limit=1)
            if link:
                line["duration_minutes"] = link.duration_minutes
            action["context"]["default_method_ids"] = [Command.create(line)]
        return action
