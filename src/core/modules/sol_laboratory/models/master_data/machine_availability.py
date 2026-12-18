from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import format_date

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_SAMPLE,
)
from odoo.addons.sol_laboratory.constants.xml_ids import MACHINE_LIVE_GROUPS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine as MachineBase
else:
    MachineBase = object

# How long before a calibration or maintenance is due the machine warns of it.
SERVICE_NOTICE = timedelta(days=14)
STATE_OVERRUN = "overrun"
STATE_BUSY = "busy"
STATE_MAINTENANCE = "maintenance"
STATE_CALIBRATION = "calibration_overdue"
STATE_REPAIR = "under_repair"
STATE_RETIRED = "retired"
STATE_AVAILABLE = "available"
# The live states of a machine that is kept but cannot run tests.
OUT_OF_USE_STATES = (STATE_MAINTENANCE, STATE_CALIBRATION, STATE_REPAIR)
# The live states of a machine, worst first.
STATE_ORDER = (
    STATE_OVERRUN,
    STATE_BUSY,
    STATE_MAINTENANCE,
    STATE_CALIBRATION,
    STATE_REPAIR,
    STATE_AVAILABLE,
    STATE_RETIRED,
)
AVAILABILITY_STATES = [
    (STATE_AVAILABLE, "Free"),
    (STATE_BUSY, "Busy"),
    (STATE_OVERRUN, "Overrun"),
    (STATE_MAINTENANCE, "In Maintenance"),
    (STATE_CALIBRATION, "Calibration Overdue"),
    (STATE_REPAIR, "Under Repair"),
    (STATE_RETIRED, "Retired"),
]


# Máy: what the machine is doing now, worked out from its bookings and services each time it is read.
class MachineAvailability(models.Model, MachineBase):
    _inherit = MODEL_MACHINE

    if not TYPE_CHECKING:
        # What the machine is doing now: free, running a measurement, running past the end of its booking, out of use
        # for a planned service, past its calibration, under repair or retired.
        availability_state = fields.Selection(
            AVAILABILITY_STATES,
            string="Live Status",
            compute="_compute_availability",
            search="_search_availability_state",
            groups=MACHINE_LIVE_GROUPS,
        )
        # The bookings running on the machine now.
        current_booking_ids = fields.Many2many(
            MODEL_MACHINE_BOOKING,
            string="Running Bookings",
            compute="_compute_availability",
            groups=MACHINE_LIVE_GROUPS,
        )
        # The measurements running now, each as its method and the samples it holds against its capacity.
        current_run_summary = fields.Char(
            string="Running Now", compute="_compute_availability", groups=MACHINE_LIVE_GROUPS
        )
        # When the machine is next free: after its runs, the scheduled runs that follow them without a gap and its
        # downtime; empty when it is out of use with no known end.
        next_available_at = fields.Datetime(
            string="Free From", compute="_compute_availability", groups=MACHINE_LIVE_GROUPS
        )
        # What is due soon or overdue on the machine's calibration or maintenance; empty when nothing is.
        service_warning = fields.Char(compute="_compute_service_warning")
        # Start of the machine's next scheduled run.
        next_booking_at = fields.Datetime(
            string="Next Run", compute="_compute_availability", groups=MACHINE_LIVE_GROUPS
        )

    @api.depends_context("uid")
    def _compute_availability(self):
        lives = self._live_states()
        for machine in self:
            live = lives[machine.id]
            machine.availability_state = live["state"]
            machine.current_booking_ids = live["running"]
            machine.current_run_summary = "; ".join(
                f"{run['method']} {run['samples']}/{run['capacity']}" for run in live["runs"]
            )
            machine.next_available_at = live["free_at"]
            machine.next_booking_at = live["next_booking"].starts_at if live["next_booking"] else False

    @api.depends("next_calibration_date", "next_maintenance_date")
    def _compute_service_warning(self):
        today = self.env[MODEL_SAMPLE]._company_today()
        for machine in self:
            warnings = []
            for due, overdue, soon in (
                (
                    machine.next_calibration_date,
                    self.env._("Calibration overdue since %s"),
                    self.env._("Calibration due %s"),
                ),
                (
                    machine.next_maintenance_date,
                    self.env._("Maintenance overdue since %s"),
                    self.env._("Maintenance due %s"),
                ),
            ):
                if not isinstance(due, date):
                    continue
                if due < today:
                    warnings.append(overdue % format_date(self.env, due))
                elif due <= today + SERVICE_NOTICE:
                    warnings.append(soon % format_date(self.env, due))
            machine.service_warning = "; ".join(warnings)

    def _search_availability_state(self, operator, value):
        if operator not in ("in", "not in"):
            return NotImplemented
        machines = self.sudo().search([])
        lives = machines._live_states()
        matching = [machine_id for machine_id, live in lives.items() if live["state"] in value]
        return Domain("id", operator, matching)

    def _open_bookings(self, now):
        """The bookings of the machines running now or scheduled to end after now, by machine."""
        bookings = (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("machine_id", "in", self.ids)
                & Domain("status", "in", ("scheduled", "in_progress"))
                & (Domain("status", "=", "in_progress") | Domain("ends_at", ">", now))
            )
        )
        by_machine = defaultdict(self.env[MODEL_MACHINE_BOOKING].sudo().browse)
        for booking in bookings:
            by_machine[booking.machine_id.id] |= booking
        return by_machine

    def _live_states(self, now=None):
        """The live state of each machine at the same moment, by machine id."""
        now = now or fields.Datetime.now()
        by_machine = self._open_bookings(now)
        return {machine.id: machine.sudo()._live_state(by_machine[machine.id], now) for machine in self}

    def _live_state(self, bookings, now):
        """What the machine does at now given its open bookings: its state, when it is free, what runs on it and its
        next scheduled run."""
        self.ensure_one()
        running = bookings.filtered(lambda booking: booking.status == "in_progress")
        downtime = self._downtimes(now, now + timedelta(seconds=1))[:1]
        state, free_at = STATE_AVAILABLE, now
        if self.status == "retired" or not self.active:
            state, free_at = STATE_RETIRED, None
        elif self.status == "under_repair":
            state, free_at = STATE_REPAIR, None
        elif downtime:
            state, free_at = STATE_MAINTENANCE, downtime.downtime_end
        elif self._usable_until() <= now:
            state, free_at = STATE_CALIBRATION, None
        elif running:
            # A measurement past its end holds the machine only while its tester or head asked for more time.
            running = running.filtered(
                lambda booking: not (booking.ends_at and booking.ends_at <= now) or booking._holds_until(now)
            )
        if state == STATE_AVAILABLE and running:
            past_end = running.filtered(lambda booking: booking.ends_at and booking.ends_at <= now)
            if past_end:
                state = STATE_OVERRUN
                held = past_end._held_until(now)
                free_at = None if held == datetime.max else held
            else:
                state, free_at = STATE_BUSY, max(running.mapped("ends_at"))
        scheduled = bookings.filtered(lambda booking: booking.status == "scheduled" and booking.starts_at)
        if free_at:
            free_at = self._free_after(free_at, scheduled)
        return {
            "state": state,
            "free_at": free_at or False,
            "running": running,
            "runs": self._runs(running),
            "downtime": downtime,
            "next_booking": scheduled.filtered(lambda booking: booking.starts_at >= now).sorted("starts_at")[:1],
        }

    def _free_after(self, moment, scheduled):
        """The first moment from the given one that no scheduled booking or downtime of the machine covers."""
        self.ensure_one()
        changed = True
        while changed:
            changed = False
            for booking in scheduled:
                if booking.starts_at <= moment < booking.ends_at:
                    moment, changed = booking.ends_at or moment, True
            for service in self._downtimes(moment, moment + timedelta(seconds=1)):
                moment, changed = service.downtime_end or moment, True
        return moment

    def _runs(self, running):
        """The measurements running on the machine, those sharing one interval counted together against the capacity
        of the machine for their method."""
        self.ensure_one()
        groups = defaultdict(self.env[MODEL_MACHINE_BOOKING].sudo().browse)
        for booking in running:
            groups[booking.method_id.id, booking.starts_at, booking.ends_at] |= booking
        links = self.env[MODEL_MACHINE_METHOD].sudo()
        runs = []
        for (method_id, start, end), group in groups.items():
            link = links.search([("machine_id", "=", self.id), ("method_id", "=", method_id)], limit=1)
            runs.append(
                {
                    "bookings": group,
                    "method": group.method_id.name or "",
                    "samples": len(group.sample_test_id.sample_id) or len(group),
                    "capacity": link.capacity or len(group),
                    "start": start,
                    "end": end,
                }
            )
        return runs

    def action_open_timeline(self):
        """The machine's bookings on the lab workload timeline."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_machine_workload")
        action["domain"] = [("machine_id", "=", self.id)]
        action["context"] = {"timeline_row_field": "machine_id"}
        action["name"] = self.display_name
        return action
