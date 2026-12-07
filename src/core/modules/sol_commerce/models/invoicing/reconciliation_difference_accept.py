from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import (
    MODEL_PAYMENT_TRANSACTION,
    MODEL_RECONCILIATION_DAY,
    MODEL_RECONCILIATION_DIFFERENCE_ACCEPT,
)

if TYPE_CHECKING:
    from medilab_model_types import (
        Model_medilab_reconciliation_difference_accept as ReconciliationDifferenceAcceptBase,
    )
else:
    ReconciliationDifferenceAcceptBase = object


# Chấp nhận chênh lệch đối soát
class ReconciliationDifferenceAccept(models.TransientModel, ReconciliationDifferenceAcceptBase):
    _name = MODEL_RECONCILIATION_DIFFERENCE_ACCEPT
    _description = "Accept Reconciliation Differences"

    if not TYPE_CHECKING:
        # The open day whose differences are accepted.
        day_id = fields.Many2one(MODEL_RECONCILIATION_DAY, required=True, ondelete="cascade")
        # The transfers of the day whose difference is not accepted yet.
        transaction_ids = fields.Many2many(MODEL_PAYMENT_TRANSACTION, compute="_compute_transaction_ids")
        # Why the accountant accepts these differences.
        note = fields.Text(string="Reason", required=True)

    @api.depends("day_id")
    def _compute_transaction_ids(self):
        for wizard in self:
            wizard.transaction_ids = wizard.day_id.transaction_ids.filtered(
                lambda tx: tx.reconciliation_state == "difference"
            )

    def action_accept(self):
        self.ensure_one()
        if self.day_id.status == "locked":
            raise UserError(self.env._("A locked day stays locked."))
        if not self.transaction_ids:
            raise UserError(self.env._("This day has no differences to accept."))
        # The accountant cannot write PayOS transactions; the acceptance is the only change made here.
        self.transaction_ids.sudo().with_context(payment_safe_write=True).write(
            {
                "difference_accepted_by_id": self.env.user.id,
                "difference_accepted_at": fields.Datetime.now(),
                "difference_note": self.note,
            }
        )
        return {"type": "ir.actions.act_window_close"}
