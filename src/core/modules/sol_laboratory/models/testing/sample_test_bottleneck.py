from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_PERSON, MODEL_SAMPLE_TEST
from odoo.addons.sol_laboratory.models.testing.machine_booking import HORIZON_DAYS, _slot_length

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestBottleneckBase
else:
    SampleTestBottleneckBase = object

BOTTLENECKS = [
    ("no_usable_machine", "No usable machine"),
    ("tester_hours_full", "Testers' hours full"),
    ("machine_capacity_full", "Machine schedule full"),
    ("room_unavailable", "Room unavailable"),
]


# Chỉ Tiêu Của Mẫu: what keeps a test the plan cannot finish by its internal due date from a slot in time.
class SampleTestBottleneck(models.Model, SampleTestBottleneckBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # What keeps the test without a slot that finishes by its internal due date: no machine linked to its method is
        # fit to use, the machines are booked, a room of its steps is taken, or the authorized testers have no working
        # time left; empty while it has such a slot.
        schedule_bottleneck = fields.Selection(BOTTLENECKS, string="Bottleneck", compute="_compute_schedule_bottleneck")

    @api.depends("at_risk", "outsourcing_suggested", "tester_not_free", "status", "due_date")
    def _compute_schedule_bottleneck(self):
        for test in self:
            test.schedule_bottleneck = test._schedule_bottleneck()

    def _schedule_bottleneck(self):
        """The first resource, in the order machines, rooms, testers, that leaves the test without a slot by its due
        date: a slot is looked for on the machines alone, at any hour, around the department's bookings and plan, then
        with the rooms of its steps; when both have one, the testers' working time is what is missing. False for a test
        that has a slot in time, one running, one past its due date and one nobody of its department may test."""
        self.ensure_one()
        test = self.sudo()
        bookings = test.booking_ids
        if (
            not (test.at_risk or test.outsourcing_suggested or test.tester_not_free)
            or test.status not in ("waiting", "assigned", "testing")
            or "in_progress" in bookings.mapped("status")
        ):
            return False
        department = test._testing_department()
        booking_model = self.env[MODEL_MACHINE_BOOKING].sudo()
        now = fields.Datetime.now()
        not_after = test.due_date or now + timedelta(days=HORIZON_DAYS)
        if not department or not_after <= now:
            return False
        people = test._testing_task().assignee_id or booking_model._authorized_people(department, test).get(
            test.parameter_id.id
        )
        if not people:
            return False
        usable = [option for option in booking_model._slot_options(test, department) if _fit(option[1], now)]
        if not usable:
            return "no_usable_machine"
        # The slots the plan gave the department's other tests hold their machines and rooms.
        planned = booking_model.search(
            Domain("department_id", "=", department.id)
            & Domain("status", "=", "proposed")
            & Domain("starts_at", "!=", False)
            & Domain("id", "not in", bookings.ids)
        )
        nobody = self.env[MODEL_PERSON]

        # Machines and rooms are looked at around the clock: outside working hours, OverTime is what they lack.
        def has_slot(with_rooms):
            return any(
                booking_model._free_slot(
                    machine,
                    _slot_length(minutes),
                    nobody,
                    not_after,
                    ignore=bookings,
                    working=[(now, not_after)],
                    rooms=rooms if with_rooms else (),
                    way=way,
                    sample=test.sample_id,
                    planned=planned,
                )
                for way, machine, minutes, rooms in usable
            )

        if not has_slot(with_rooms=False):
            return "machine_capacity_full"
        if not has_slot(with_rooms=True):
            return "room_unavailable"
        if booking_model._recommend_slot(test, list(people), department, planned=planned, ignore=bookings):
            return False
        return "tester_hours_full"


def _fit(machine, now):
    """True for no machine, or a machine in use with a valid calibration and no overdue maintenance."""
    if not machine:
        return True
    maintenance_due = machine._maintenance_due_end()
    return machine._usable_until() > now and not (maintenance_due and maintenance_due <= now)
