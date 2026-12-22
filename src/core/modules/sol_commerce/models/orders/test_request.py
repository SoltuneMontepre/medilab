from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import STATUS_COMPLETED, STATUS_CONFIRMED
from odoo.addons.sol_commerce.models.orders.sale_order_confirmation import AWAITING_SAMPLE_STATUSES
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestBase
else:
    TestRequestBase = object


# Yêu Cầu Thử Nghiệm: receiving a test request's samples ends the start of their collection, completing its testing
# asks the accountant to invoice an order on credit, and issuing its report completes its sale order.
class TestRequest(models.Model, TestRequestBase):
    _inherit = MODEL_TEST_REQUEST

    @api.model_create_multi
    def create(self, vals_list):
        # Confirming an order creates its test request with the system's rights; nobody creates one by hand.
        if not self.env.su:
            raise UserError(self.env._("A test request comes from a confirmed order. Confirm the order to create it."))
        return super().create(vals_list)

    def _sale_order(self):
        """The order the request was made for; empty for a request the laboratory took without an order."""
        self.ensure_one()
        return self.env[MODEL_SALE_ORDER].sudo().search([("test_request_id", "=", self.id)], limit=1)

    def _set_status(self, status):
        result = super()._set_status(status)
        if status not in (*AWAITING_SAMPLE_STATUSES, "cancelled"):
            # The samples arrived, collected or brought by the customer: no collection is left to start.
            for request in self:
                request._sale_order()._close_collection_start_task()
        if status == "completed":
            for request in self:
                request._sale_order()._create_final_invoice_task()
        elif status in ("testing", "awaiting_approval"):
            for request in self:
                request._sale_order()._cancel_final_invoice_task()
        if status == "reported":
            for request in self:
                order = request._sale_order()
                if order.order_status == STATUS_CONFIRMED:
                    order._set_status(STATUS_COMPLETED)
        return result
