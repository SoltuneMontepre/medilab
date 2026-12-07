from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION_MIXIN,
    MODEL_TESTING_METHOD,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_method as MachineMethodBase
else:
    MachineMethodBase = object

# Fields that change where the plans place the tests of a method.
REPLAN_FIELDS = {"machine_id", "method_id", "duration_minutes", "capacity"}


# Links testing methods to the machines that run them, with the booking duration and capacity.
class MachineMethod(models.Model, MachineMethodBase):
    _name = MODEL_MACHINE_METHOD
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Machine for a Testing Method"
    _order = "machine_id, id"
    _permission_actions = ("create", "edit", "delete")

    if not TYPE_CHECKING:
        # The machine.
        machine_id = fields.Many2one(MODEL_MACHINE, required=True, ondelete="restrict")
        # The testing method the machine runs; every way of testing that uses it can be booked on the machine.
        method_id = fields.Many2one(
            MODEL_TESTING_METHOD, required=True, ondelete="cascade", index=True, string="Testing Method"
        )
        # Minutes a booking of the method takes on the machine, covering preparation, measurement and time to repeat a
        # failed measurement; the booking rounds it up to whole slots.
        duration_minutes = fields.Integer(required=True, string="Duration (minutes)")
        # Samples one interval of the machine holds for bookings of the method; several parameters of one sample take
        # one place.
        capacity = fields.Integer(required=True, default=1)

    _machine_method_unique = models.Constraint(
        "UNIQUE(machine_id, method_id)", "The machine is already linked to this testing method."
    )
    _duration_positive = models.Constraint("CHECK(duration_minutes > 0)", "A booking takes at least one minute.")
    _capacity_positive = models.Constraint("CHECK(capacity >= 1)", "A machine holds at least one sample.")

    @api.depends("machine_id", "method_id")
    def _compute_display_name(self):
        for link in self:
            link.display_name = f"{link.machine_id.code} – {link.method_id.code}"

    # A machine linked to a method lets its ways be timed, which may complete their setup.
    @api.model_create_multi
    def create(self, vals_list):
        links = super().create(vals_list)
        links._close_completed_setup()
        links._replan(links.method_id, links.machine_id)
        return links

    def _close_completed_setup(self):
        ways = self.env[MODEL_PARAMETER_METHOD].sudo().search([("method_id", "in", self.method_id.ids)])
        ways._close_completed_setup()

    def write(self, vals):
        if "capacity" in vals and self.machine_id:
            # Booking placement writes the same rows, so a concurrent capacity change retries with a fresh snapshot.
            self.env.cr.execute(
                SQL(
                    "UPDATE %s SET write_date = write_date WHERE id IN %s",
                    SQL.identifier(self.env[MODEL_MACHINE]._table),
                    tuple(self.machine_id.ids),
                )
            )
        methods, machines = self.method_id, self.machine_id
        result = super().write(vals)
        if "method_id" in vals:
            self._close_completed_setup()
        if REPLAN_FIELDS & set(vals):
            self._replan(methods | self.method_id, machines | self.machine_id)
        return result

    def unlink(self):
        methods, machines = self.method_id, self.machine_id
        result = super().unlink()
        self._replan(methods, machines)
        return result

    def _replan(self, methods, machines):
        # Which machines run a method, how long and how many samples they take decide where the plans place its tests.
        self.env[MODEL_MACHINE_BOOKING]._replan_for_methods(methods, machines)

    @api.constrains("capacity")
    def _check_booked_capacity(self):
        for link in self:
            self.env[MODEL_MACHINE_BOOKING]._check_machine_method_capacity(link)

    def _in_use_domain(self):
        # A link keeps its machine in use while its testing method is active.
        return Domain("method_id.active", "=", True)
