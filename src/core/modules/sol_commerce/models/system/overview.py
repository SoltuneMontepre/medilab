from typing import TYPE_CHECKING

from odoo import api, models
from odoo.fields import Domain

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_MOVE, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import STATUS_COMPLETED, STATUS_CONFIRMED
from odoo.addons.sol_commerce.constants.xml_ids import INVOICE_ACTION, ORDER_ACTION
from odoo.addons.sol_laboratory.constants.models import MODEL_OVERVIEW
from odoo.addons.sol_laboratory.models.system.overview import (
    GROUP_EXTRA,
    TONE_DANGER,
    TONE_INFO,
    TONE_MUTED,
    TONE_SUCCESS,
    TONE_WARNING,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_overview as OverviewBase
else:
    OverviewBase = object

CUSTOMER_INVOICE = Domain("move_type", "=", "out_invoice")
POSTED_INVOICE = CUSTOMER_INVOICE & Domain("state", "=", "posted")
INVOICE_STATE_TONES = {"draft": TONE_MUTED, "cancel": TONE_DANGER}
PAYMENT_STATE_TONES = {
    "not_paid": TONE_WARNING,
    "partial": TONE_INFO,
    "in_payment": TONE_INFO,
    "paid": TONE_SUCCESS,
    "reversed": TONE_MUTED,
    "blocked": TONE_DANGER,
}
ORDER_ICON = "shopping_cart"
INVOICE_ICON = "receipt_long"


# Bảng Thông Tin
class Overview(models.AbstractModel, OverviewBase):
    _inherit = MODEL_OVERVIEW

    @api.model
    def _overview_sections(self):
        return [*super()._overview_sections(), self._order_section(), self._invoice_section()]

    @api.model
    def _order_section(self):
        labels = dict(self.env[MODEL_SALE_ORDER]._fields["order_status"]._description_selection(self.env))
        confirmed = [("order_status", "=", STATUS_CONFIRMED)]
        tiles = [
            self._total_tile(ORDER_ACTION, [("order_status", "in", (STATUS_CONFIRMED, STATUS_COMPLETED))]),
            self._tile(STATUS_CONFIRMED, labels[STATUS_CONFIRMED], TONE_INFO, ORDER_ACTION, confirmed),
            self._tile(
                STATUS_COMPLETED,
                labels[STATUS_COMPLETED],
                TONE_SUCCESS,
                ORDER_ACTION,
                [("order_status", "=", STATUS_COMPLETED)],
            ),
        ]
        tiles += self._deadline_tiles("committed_date", ORDER_ACTION, confirmed, timed=False)
        return self._section("orders", ORDER_ACTION, tiles, ORDER_ICON)

    @api.model
    def _invoice_section(self):
        left_to_pay = POSTED_INVOICE & Domain("amount_residual", ">", 0)
        tiles = [self._total_tile(INVOICE_ACTION, CUSTOMER_INVOICE)]
        tiles += self._status_tiles(MODEL_ACCOUNT_MOVE, "state", INVOICE_STATE_TONES, INVOICE_ACTION, CUSTOMER_INVOICE)
        tiles[2:2] = self._status_tiles(
            MODEL_ACCOUNT_MOVE, "payment_state", PAYMENT_STATE_TONES, INVOICE_ACTION, POSTED_INVOICE
        )
        tiles.append(
            self._tile(
                "left_to_pay", self.env._("Left to pay"), TONE_WARNING, INVOICE_ACTION, left_to_pay, group=GROUP_EXTRA
            )
        )
        tiles += self._deadline_tiles("invoice_date_due", INVOICE_ACTION, left_to_pay, timed=False)
        return self._section("invoices", INVOICE_ACTION, tiles, INVOICE_ICON)
