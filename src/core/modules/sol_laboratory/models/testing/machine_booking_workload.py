from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_OPERATIONS_BOARD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.models.testing.operations_board import SCOPE_DEPARTMENT, SCOPE_LAB, SCOPE_PERSONAL

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingBase
else:
    MachineBookingBase = object


# Lịch Đặt Máy: the rows of the lab workload timeline, so that idle machines and testers show as well.
class MachineBookingWorkload(models.Model, MachineBookingBase):
    _inherit = MODEL_MACHINE_BOOKING

    @api.model
    def get_timeline_rows(self, group_field):
        """The rows of the workload timeline grouped by the field, each with what it does now: every machine, tester or
        department of the user's scope, the whole laboratory for its head, the department for a head of department
        and the tester's own machines and self for a tester. Someone outside the laboratory gets none."""
        board = self.env[MODEL_OPERATIONS_BOARD]
        scope = board._board_scope()
        if not scope:
            return []
        if group_field == "machine_id":
            return self._machine_rows(scope)
        if group_field == "person_id":
            return self._person_rows(scope)
        if group_field == "department_id" and scope != SCOPE_PERSONAL:
            departments = self.env[MODEL_DEPARTMENT].sudo()
            if scope == SCOPE_DEPARTMENT:
                departments = board._board_department()
            else:
                departments = self.env[MODEL_PERSON].sudo().search([("department_id", "!=", False)]).department_id
            return [
                {"id": department.id, "label": department.display_name} for department in departments.sorted("name")
            ]
        return []

    def _machine_rows(self, scope):
        board = self.env[MODEL_OPERATIONS_BOARD]
        bookings = self.search(Domain("status", "in", ("proposed", "scheduled", "in_progress")))
        machines = board._board_machines(scope, bookings.sudo())
        if scope == SCOPE_PERSONAL:
            machines = bookings.sudo().machine_id
        labels = dict(self.env[MODEL_MACHINE]._fields["availability_state"]._description_selection(self.env))
        lives = machines._live_states()
        rows = []
        for machine in machines.sorted("name"):
            live = lives[machine.id]
            rows.append(
                {
                    "id": machine.id,
                    "label": machine.display_name,
                    "state": live["state"],
                    "state_label": labels[live["state"]],
                    "detail": "; ".join(f"{run['method']} {run['samples']}/{run['capacity']}" for run in live["runs"]),
                    "free_at": fields.Datetime.to_string(live["free_at"]) if live["free_at"] else False,
                    "capacities": {str(link.method_id.id): link.capacity for link in machine.method_ids},
                }
            )
        return rows

    def _person_rows(self, scope):
        person_model = self.env[MODEL_PERSON]
        if scope == SCOPE_PERSONAL:
            people = person_model._current()
        else:
            people = self.env[MODEL_PARAMETER_AUTHORIZATION].sudo().search([]).person_id
            if scope != SCOPE_LAB:
                people = people.filtered(
                    lambda person: person.department_id == self.env[MODEL_OPERATIONS_BOARD]._board_department()
                )
        running = (
            self.sudo()
            .search(Domain("person_id", "in", people.ids) & Domain("status", "=", "in_progress"))
            .grouped("person_id")
        )
        return [
            {
                "id": person.id,
                "label": person.display_name,
                "detail": ", ".join(name for name in running[person].mapped("display_name") if name)
                if person in running
                else "",
                "state": "busy" if person in running else "available",
            }
            for person in people.sorted("name")
        ]
