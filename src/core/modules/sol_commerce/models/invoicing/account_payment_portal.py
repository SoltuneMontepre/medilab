from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT

if TYPE_CHECKING:
    from medilab_model_types import Model_account_payment as AccountPaymentBase
else:
    AccountPaymentBase = object


# Thanh toán: the page a notice about the payment opens in the portal.
class AccountPaymentPortal(models.Model, AccountPaymentBase):
    _inherit = MODEL_ACCOUNT_PAYMENT

    def _portal_notice_url(self):
        """The page of the invoice the payment is for; none when it is for no invoice."""
        self.ensure_one()
        invoice = self.invoice_ids[:1]
        return f"/my/invoices/{invoice.id}" if invoice else None
