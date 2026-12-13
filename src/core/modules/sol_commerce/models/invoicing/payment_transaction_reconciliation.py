from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_PAYMENT_TRANSACTION
from odoo.addons.sol_commerce.models.invoicing.account_payment import CONFIRMED_STATES

if TYPE_CHECKING:
    from medilab_model_types import Model_payment_transaction as PaymentTransactionBase
else:
    PaymentTransactionBase = object

RECONCILIATION_STATES = [
    ("matched", "Matched"),
    ("missing", "Missing payment"),
    ("review", "Awaiting confirmation"),
    ("difference", "Difference"),
    ("accepted", "Difference accepted"),
    ("incomplete", "Not completed"),
]


# Giao dịch thanh toán: how a PayOS transfer compares with the payment recorded for it.
class PaymentTransactionReconciliation(models.Model, PaymentTransactionBase):
    _inherit = MODEL_PAYMENT_TRANSACTION

    if not TYPE_CHECKING:
        # How the transfer compares with its payment on the reconciliation day.
        reconciliation_state = fields.Selection(
            RECONCILIATION_STATES, string="Reconciliation", compute="_compute_reconciliation_state"
        )
        # Amount of the payment recorded for the transfer.
        payment_amount = fields.Monetary(related="payment_id.amount", string="Payment amount")
        # The accountant who accepted the difference between the transfer and its payment.
        difference_accepted_by_id = fields.Many2one("res.users", readonly=True, copy=False)
        # When the difference was accepted.
        difference_accepted_at = fields.Datetime(readonly=True, copy=False)
        # Why the accountant accepted the difference.
        difference_note = fields.Text(readonly=True, copy=False)

    @api.depends(
        "state",
        "payment_id.state",
        "payment_id.amount",
        "payment_id.exceeds_residual",
        "amount",
        "difference_accepted_at",
    )
    def _compute_reconciliation_state(self):
        for transaction in self:
            transaction.reconciliation_state = transaction._reconciliation_state()

    def _reconciliation_state(self):
        self.ensure_one()
        payment = self.payment_id
        if self.state != "done":
            return "incomplete"
        if not payment:
            return "missing"
        if payment.state == "draft":
            return "review"
        if self._amount_differs():
            return "accepted" if self.difference_accepted_at else "difference"
        return "matched"

    def _amount_differs(self):
        """A rejected payment, an overpayment, or a posted payment whose amount differs from the transfer."""
        payment = self.payment_id
        return payment.state not in CONFIRMED_STATES or payment.exceeds_residual or payment.amount != self.amount
