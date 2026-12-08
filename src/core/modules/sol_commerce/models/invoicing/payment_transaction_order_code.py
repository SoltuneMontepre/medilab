from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_PAYMENT_TRANSACTION
from odoo.addons.sol_commerce.constants.xml_ids import PAYOS_ORDER_SEQUENCE

if TYPE_CHECKING:
    from medilab_model_types import Model_payment_transaction as PaymentTransactionBase
else:
    PaymentTransactionBase = object

# Order codes start at the seconds from this moment, in UTC, to the creation of the database. A database created
# before September 2057 starts within the nine digits of a bank memo.
PAYOS_ORDER_CODE_EPOCH = datetime(2026, 1, 1)
DATABASE_CREATED_PARAMETER = "database.create_date"


# Giao dịch thanh toán: the order codes PayOS knows its payment links by.
class PaymentTransactionOrderCode(models.Model, PaymentTransactionBase):
    _inherit = MODEL_PAYMENT_TRANSACTION

    @api.model
    def _payos_order_sequence(self):
        return self.env.ref(PAYOS_ORDER_SEQUENCE).sudo()

    @api.model
    def _payos_first_order_code(self):
        """The first order code of this database. A database created later starts above the codes of an earlier one,
        which a PayOS channel keeps after the database is gone."""
        created = self.env["ir.config_parameter"].sudo().get_str(DATABASE_CREATED_PARAMETER)
        try:
            moment = fields.Datetime.to_datetime(created)
        except ValueError:
            moment = None
        moment = moment or fields.Datetime.now()
        return int((moment - PAYOS_ORDER_CODE_EPOCH).total_seconds())

    @api.model
    def _payos_start_order_codes(self):
        """Raise the order-code sequence to the first code of this database. It is never lowered."""
        sequence = self._payos_order_sequence()
        first = self._payos_first_order_code()
        # Odoo keeps the next number it read earlier in the transaction, which a code taken since has passed.
        sequence.invalidate_recordset(["number_next_actual"])
        if sequence.number_next_actual < first:
            sequence.write({"number_next": first})

    @api.model
    def _payos_next_order_code(self):
        return self._payos_order_sequence().next_by_id()

    def _payos_change_order_code(self):
        """Give the link the next order code, because PayOS holds its code for another order. Webhooks, polls and
        later transfers find the link by the new code."""
        self.ensure_one()
        taken = self._payos_order_code()
        order_code = self._payos_next_order_code()
        self.with_context(payment_safe_write=True).write({"reference": order_code, "provider_reference": order_code})
        self._audit(
            "integration",
            self.env._(
                "PayOS holds the order code %(taken)s for another order, so the payment link uses %(code)s",
                taken=taken,
                code=order_code,
            ),
        )
        return order_code
