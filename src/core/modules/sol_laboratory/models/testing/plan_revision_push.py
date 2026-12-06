from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
    MODEL_PLAN_REVISION,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_PLAN_REVISION_PUSH_BACK
from odoo.addons.sol_laboratory.constants.xml_ids import BOOKING_READER_GROUPS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_plan_revision as PlanRevisionPushBase
else:
    PlanRevisionPushBase = object


# Phương Án Xếp Lại Lịch: a head pushes back the rest of a machine's day to fit urgent work in.
class PlanRevisionPush(models.Model, PlanRevisionPushBase):
    _inherit = MODEL_PLAN_REVISION

    if not TYPE_CHECKING:
        # The urgent booking a push-back fits in.
        urgent_booking_id = fields.Many2one(
            MODEL_MACHINE_BOOKING, readonly=True, ondelete="cascade", groups=BOOKING_READER_GROUPS
        )
        # The machine the urgent booking takes.
        urgent_machine_id = fields.Many2one(
            MODEL_MACHINE, readonly=True, ondelete="restrict", groups=BOOKING_READER_GROUPS
        )
        # When the urgent booking starts.
        urgent_starts_at = fields.Datetime(string="Urgent Start", readonly=True, groups=BOOKING_READER_GROUPS)
        # How many minutes the push-back moves the rest of the machine's day.
        shift_minutes = fields.Integer(readonly=True)
        # Who asked for the push-back.
        requested_by_id = fields.Many2one(MODEL_PERSON, readonly=True, ondelete="set null")

    def _after_moves(self):
        """Once the day is pushed back, the urgent booking takes the slot it made free and is reserved."""
        super()._after_moves()
        for revision in self.sudo().filtered(lambda item: item.kind == "push_back" and bool(item.urgent_booking_id)):
            booking = revision.urgent_booking_id
            booking._propose(revision.urgent_starts_at, revision.urgent_machine_id)
            booking.action_approve()

    def _notify_push_back(self):
        """Ask the head of each department whose bookings wait to move to allow the push-back."""
        self.ensure_one()
        revision = self.sudo()
        waiting = revision.move_ids.filtered(lambda move: move.status == "proposed")
        heads = waiting.department_id.manager_id.user_id - self.env.user
        if not heads:
            return
        urgent = revision.urgent_booking_id
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_PLAN_REVISION_PUSH_BACK,
            revision,
            f"plan_revision:{revision.id}:push_back",
            lambda env: env._(
                "Urgent %(booking)s asks to push back %(count)s bookings on %(machine)s by %(minutes)s minutes.",
                booking=urgent.display_name,
                count=len(waiting),
                machine=revision.urgent_machine_id.display_name,
                minutes=revision.shift_minutes,
            ),
            subject=urgent.display_name,
            partners=heads.partner_id,
        )
