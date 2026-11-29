from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING
from odoo.addons.sol_laboratory.models.testing.machine_booking import _rooms_end, _slot_length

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
