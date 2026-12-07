from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_PUSH,
    MODEL_MACHINE_METHOD,
    MODEL_OVERTIME,
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TEST_ROUTE,
    MODEL_TASK_REASSIGN,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_planning_board as PlanningBoardActionsBase
else:
    PlanningBoardActionsBase = object

OPEN_BOOKING_STATUSES = ("proposed", "scheduled", "in_progress")
OUTSOURCE_GROUP = "sol_laboratory.group_permission_subcontract_dispatch_create_all"
WAY_OUT_ACTIONS = {
    "urgent": "sol_laboratory.action_medilab_sample_test_urgent_mark",
    "due_date": "sol_laboratory.action_medilab_sample_test_due_date_change",
    "outsource": "sol_laboratory.action_medilab_sample_test_outsource",
}


# Bảng Lập Kế Hoạch: what the head does on the board, each through the dialog or action that checks it.
class PlanningBoardActions(models.AbstractModel, PlanningBoardActionsBase):
    _inherit = MODEL_PLANNING_BOARD

    def _ways_out(self, test, booking):
        """The ways out the user may take for a test that needs attention, the likeliest to keep its date first. A
        measurement past its end is kept on its machine or not; a missed start is rescheduled; a move asked for past the
        due date needs a later due date."""
        test = test.with_env(self.env)
        mine = booking.with_env(self.env)
        if booking.status == "in_progress":
            return ["keep"] if mine._is_overrun() and (mine.can_report_overrun or mine.can_review_overrun) else []
        if booking.status == "scheduled":
            if booking.has_move_request and test.can_change_due_date:
                return ["due_date"]
            return ["reschedule"] if booking.is_missed and mine._booking_rights()[0][0] else []
        ways = []
        can_book = booking.status == "proposed" and mine._booking_rights()[0][0]
        if can_book and test.priority == "urgent" and booking.person_id:
            ways.append("push_back")
        if can_book:
            ways.append("book")
        if test.tester_id and self.env[MODEL_OVERTIME]._has_permission("create"):
            ways.append("overtime")
        if test.can_mark_urgent and not test.marked_urgent:
            ways.append("urgent")
        if test.can_change_due_date:
            ways.append("due_date")
        if (
            test.status in ("waiting", "assigned")
            and test.sudo().outsourcing_method_ids
            and (test.outsourcing_suggested or test.tested_by_my_department)
            and self.env.user.has_group(OUTSOURCE_GROUP)
        ):
            ways.append("outsource")
        if booking.status == "proposed" and booking.is_pinned and "book" in ways:
            ways.append("return")
        return ways

    def _planned_booking(self, booking_id):
        """The booking, when it belongs to a department the user plans."""
        booking = self.env[MODEL_MACHINE_BOOKING].sudo().browse(int(booking_id)).exists()
        if not booking or booking.department_id not in self._planning_departments():
            raise UserError(self.env._("This booking is not in a department you plan."))
        return booking

    @api.model
    def action_book_slot(self, booking_id, machine_id=None, person_id=None, start=None):
        """Open Book Machine on the proposed booking with the machine, tester and start dropped on the board."""
        booking = self._planned_booking(booking_id)
        if booking.status != "proposed":
            raise UserError(
                self.env._("%s is already scheduled; it moves through a plan revision.", booking.display_name)
            )
        context = {}
        if machine_id:
            machine = self.env[MODEL_MACHINE].sudo().browse(int(machine_id))
            linked = (
                self.env[MODEL_MACHINE_METHOD]
                .sudo()
                .search_count(
                    Domain("method_id", "=", booking.method_id.id) & Domain("machine_id", "=", machine.id), limit=1
                )
            )
            if not linked:
                raise UserError(
                    self.env._(
                        "%(machine)s is not linked to %(method)s, the method of %(booking)s.",
                        machine=machine.display_name,
                        method=booking.method_id.display_name,
                        booking=booking.display_name,
                    )
                )
            context["default_machine_id"] = machine.id
        # A tester row names the tester; otherwise an unassigned test takes the tester the plan holds for it.
        if person_id:
            context["default_person_id"] = int(person_id)
        elif not booking.person_id and booking.held_person_id:
            context["default_person_id"] = booking.held_person_id.id
        if start:
            context["default_starts_at"] = start
        action = self.env[MODEL_MACHINE_BOOKING].browse(booking.ids).action_book()
        action["context"] = {**action["context"], **context}
        action["views"] = [(False, "form")]
        return action

    @api.model
    def action_way_out(self, test_id, way):
        """Open the dialog of one way out for a test of a department the user plans."""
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
        mine = self.env[MODEL_MACHINE_BOOKING].browse(booking.ids)
        if way == "keep":
            return {**mine.action_report_overrun(), "views": [(False, "form")]}
        if way == "reschedule":
            mine.action_reschedule()
            return False
        if way == "book":
            return self.action_book_slot(booking.id)
        if way == "push_back":
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Push Back the Day"),
                "res_model": MODEL_MACHINE_BOOKING_PUSH,
                "views": [(False, "form")],
                "target": "new",
                "context": {"default_booking_id": booking.id},
            }
        if way == "return":
            mine.action_return_to_plan()
            return False
        if way == "overtime":
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Plan OverTime"),
                "res_model": MODEL_OVERTIME,
                "views": [(False, "form")],
                "target": "new",
                "context": {"default_person_id": test.sudo().tester_id.id},
            }
        action = self.env["ir.actions.act_window"]._for_xml_id(WAY_OUT_ACTIONS[way])
        action["context"] = {"default_sample_test_id": test.id}
        if way == "due_date":
            action["context"]["default_due_date"] = fields.Datetime.to_string(test.sudo().due_date)
        return action

    @api.model
    def action_route_test(self, test_id):
        """The Lab Head's dialog to route a test that no department tests."""
        self.env[MODEL_SAMPLE_TEST_ROUTE]._check_routing()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Route Test"),
            "res_model": MODEL_SAMPLE_TEST_ROUTE,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
            "context": {"default_test_id": int(test_id)},
        }

    @api.model
    def action_plan_overtime(self, person_id=None):
        """Open the planned OverTime form from the Planning Board, pre-filling the tester when one is given."""
        if not self.env[MODEL_OVERTIME]._has_permission("create"):
            raise AccessError(self.env._("You may not record planned OverTime."))
        context = {"default_person_id": int(person_id)} if person_id else {}
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Plan OverTime"),
            "res_model": MODEL_OVERTIME,
            "views": [(False, "form")],
            "target": "new",
            "context": context,
        }

    @api.model
    def action_assign_suggested(self, department_id, suggestions):
        """Assign each test to the tester the head saw suggested in the preview, as {test id: person id}, in the order the
        plan places them. A test whose suggestion changed meanwhile, or that has a tester now, is skipped with why, so
        nothing is assigned that the head did not see. Assigning reserves the test's slot when it is free."""
        department = self._planning_department(department_id)
        tests = self.env[MODEL_SAMPLE_TEST].sudo().browse([int(key) for key in suggestions]).exists()
        keys = tests._plan_keys(department)
        assigned, skipped = [], []
        for test in tests.sorted(lambda item: keys[item.id]):
            person_id = int(suggestions[str(test.id)])
            task = test._testing_task()
            booking = test.booking_ids.filtered(lambda item: item.status == "proposed")[:1]
            if task.department_id != department:
                skipped.append({"code": test.sample_id.code, "reason": self.env._("It is not in this department.")})
                continue
            if task.assignee_id:
                skipped.append({"code": test.sample_id.code, "reason": self.env._("It has a tester now.")})
                continue
            if booking.held_person_id.id != person_id:
                skipped.append(
                    {"code": test.sample_id.code, "reason": self.env._("Its suggestion changed; check it again.")}
                )
                continue
            self.env[MODEL_TASK_REASSIGN].with_context(active_ids=task.ids).create(
                {"assignee_id": person_id}
            ).action_confirm()
            reserved = test.booking_ids.filtered(lambda item: item.status == "scheduled")[:1]
            assigned.append(
                {
                    "code": test.sample_id.code,
                    "parameter": test.parameter_id.name,
                    "tester": task.assignee_id.name,
                    "start": fields.Datetime.to_string(reserved.starts_at) if reserved else False,
                }
            )
        return {"assigned": assigned, "skipped": skipped}
