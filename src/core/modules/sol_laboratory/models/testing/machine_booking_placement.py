from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_datetime

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_MAIL_MESSAGE
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_PROPOSAL_MOVED
from odoo.addons.sol_laboratory.models.testing.machine_booking import OPEN_STATUSES, _rooms_end, _slot_length

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingPlacementBase
else:
    MachineBookingPlacementBase = object


# Lịch Đặt Máy: the one rule by which the plan, the order's simulation, approvals and plan revisions place work.
class MachineBookingPlacement(models.Model, MachineBookingPlacementBase):
    _inherit = MODEL_MACHINE_BOOKING

    @api.model
    def _choose_slot(
        self, options, people, not_after, not_before=None, sample=None, planned=None, ignore=None, working=None
    ):
        """The slot that finishes first among the options, each (way, machine, minutes, rooms), and the people, as
        (way, machine, person, start, length); None when none has a free slot by not_after. A tie goes to the option
        listed first, the machine created first, and then to the person listed first. working gives the working
        intervals of a person by id when the caller has them."""
        best, best_end = None, None
        for way, machine, minutes, rooms in options:
            length = _slot_length(minutes)
            for person in people:
                start = self._free_slot(
                    machine,
                    length,
                    person,
                    not_after,
                    not_before=not_before,
                    ignore=ignore,
                    working=(working or {}).get(person.id),
                    rooms=rooms,
                    way=way,
                    sample=sample,
                    planned=planned,
                )
                if start and (best_end is None or start + length < best_end):
                    best, best_end = (way, machine, person, start, length), start + length
        return best

    def _planned_finish(self) -> datetime | None:
        """When the booking is done with every resource: the end of its slot or of its last step in a location,
        whichever is later; None without a slot."""
        self.ensure_one()
        start, end = self.starts_at, self.ends_at
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            return None
        way = self._proposed_way() if self.status == "proposed" else self.sudo().sample_test_id.parameter_method_id
        return max(end, start + _rooms_end(self._room_steps(way)))

    @api.model
    def _slot_finish(self, slot):
        """The planned finish of a slot (way, machine, start, length) as the scheduler finds it."""
        way, _machine, start, length = slot
        return start + max(length, _rooms_end(self._room_steps(way)))

    @api.model
    def _fits(self, machine, length, person, start, rooms=(), way=None, sample=None, ignore=None, planned=None):
        """True when the slot from start is free for the person on the machine, with its rooms, as the plan would place
        it: the earliest free slot from start is start itself."""
        return start == self._free_slot(
            machine,
            length,
            person,
            start + max(length, _rooms_end(rooms)),
            start,
            ignore,
            rooms=rooms,
            way=way,
            sample=sample,
            planned=planned,
        )

    def _run_samples(self):
        """The samples of the bookings proposed or reserved in the booking's interval, its own included."""
        self.ensure_one()
        booking = self.sudo()
        if not booking.starts_at or not booking.machine_id:
            return booking.sample_test_id.sample_id
        sharing = booking.search(
            [
                ("status", "in", OPEN_STATUSES),
                ("machine_id", "=", booking.machine_id.id),
                ("method_id", "=", booking.method_id.id),
                ("starts_at", "=", booking.starts_at),
                ("ends_at", "=", booking.ends_at),
            ]
        )
        return sharing.sample_test_id.sample_id | booking.sample_test_id.sample_id

    def _notify_proposal_moved(self):
        """Tell the tester of each proposed booking the plan moved where its slot moved to, once for each new start."""
        zone = self.env.company.tz or "UTC"
        for booking in self.sudo():
            tester = booking.person_id.user_id
            start, previous = booking.starts_at, booking.previous_start
            if not tester or not start or not previous:
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_MACHINE_BOOKING_PROPOSAL_MOVED,
                booking,
                f"machine_booking:{booking.id}:{fields.Datetime.to_string(start)}:proposal_moved",
                self.env._(
                    "The proposed slot of %(booking)s moved from %(old)s to %(new)s.",
                    booking=booking.display_name,
                    old=format_datetime(self.env, previous, tz=zone),
                    new=format_datetime(self.env, start, tz=zone),
                ),
                subject=booking.display_name,
                partners=tester.partner_id,
            )
