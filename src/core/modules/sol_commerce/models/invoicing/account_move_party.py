from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_MOVE, MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_REQUEST_PARTY

if TYPE_CHECKING:
    from medilab_model_types import Model_account_move as AccountMovePartyBase
else:
    AccountMovePartyBase = object


# Hóa Đơn: the party an invoice of an order is made out to, as Sales confirmed it with the customer.
class AccountMoveParty(models.Model, AccountMovePartyBase):
    _inherit = MODEL_ACCOUNT_MOVE

    if not TYPE_CHECKING:
        # The party the invoice names, with its address, tax ID, contact, phone and e-mail; the customer when empty.
        invoice_party_id = fields.Many2one(
            MODEL_REQUEST_PARTY, string="On the Invoice", ondelete="restrict", index="btree_not_null", copy=False
        )

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._with_order_party(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(self._with_order_party(vals))

    @api.model
    def _with_order_party(self, vals):
        """The values, with the order's party on the invoice for an invoice that is given its order."""
        if not vals.get("order_id") or "invoice_party_id" in vals:
            return vals
        party = self.env[MODEL_SALE_ORDER].sudo().browse(vals["order_id"]).invoice_party_id
        return {**vals, "invoice_party_id": party.id} if party else vals
