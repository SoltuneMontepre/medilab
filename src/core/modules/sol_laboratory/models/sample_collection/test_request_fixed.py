from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestFixedBase
else:
    TestRequestFixedBase = object

# Fields fixed once the request is confirmed or comes from an order, whose customer changes only on the order.
FIXED_ONCE_CONFIRMED = ("customer_id", "request_date")


# Yêu Cầu Thử Nghiệm: the code never changes once created, since sample labels print it, and the customer and request
# date are fixed once the request is confirmed or comes from an order.
class TestRequestFixed(models.Model, TestRequestFixedBase):
    _inherit = MODEL_TEST_REQUEST

    def write(self, vals):
        if not self.env.su:
            self._check_fixed_fields(vals)
        return super().write(vals)

    def _check_fixed_fields(self, vals):
        for request in self:
            changed = [name for name in vals if request._changes(name, vals[name])]
            if "code" in changed:
                raise UserError(self.env._("The code of test request %(code)s cannot be changed.", code=request.code))
            if (request.from_order or request.status != "draft") and set(changed) & set(FIXED_ONCE_CONFIRMED):
                raise UserError(
                    self.env._(
                        "The customer and request date of test request %(code)s cannot be changed once it is "
                        "confirmed or comes from an order.",
                        code=request.code,
                    )
                )

    def _changes(self, name, value):
        """True when writing the value to a fixed field would change it."""
        if name not in ("code", *FIXED_ONCE_CONFIRMED):
            return False
        field = self._fields[name]
        return field.convert_to_cache(value, self) != field.convert_to_cache(self[name], self)
