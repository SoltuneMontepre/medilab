from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import format_list

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.feasibility import ANSWER_NO, PERFORM_REASONS
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderFeasibilityActionsBase
else:
    SaleOrderFeasibilityActionsBase = object


# Đơn Hàng: what Sales can do when the laboratory cannot perform an order: ask the departments to complete the setup of
# the ways it needs, and check again once they have.
class SaleOrderFeasibilityActions(models.Model, SaleOrderFeasibilityActionsBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # True when a way of the order lacks setup its department can complete, such as a duration or who may test it,
        # and nobody asked the department yet.
        way_setup_needed = fields.Boolean(compute="_compute_way_setup", groups="base.group_user")
        # The departments already asked to complete the setup of the order's ways, as Sales reads it.
        way_setup_waiting = fields.Char(compute="_compute_way_setup", groups="base.group_user")

    def _compute_way_setup(self):
        for order in self:
            blocked = order.can_perform == ANSWER_NO or order.confirmation_warning in PERFORM_REASONS
            ways = order._ways_to_set_up() if blocked else self.env[MODEL_PARAMETER_METHOD]
            asked = ways._setup_asked()
            order.way_setup_needed = bool(ways - asked)
            departments = format_list(self.env, asked.department_id.mapped("display_name"))
            order.way_setup_waiting = (
                self.env._("Waiting for %s to complete the setup.", departments) if asked else False
            )

    def _ways_to_set_up(self):
        """The in-house ways of the order whose setup lacks something."""
        self.ensure_one()
        ways = self.env[MODEL_PARAMETER_METHOD].sudo().concat(way for _key, way, _type in self._test_items())
        return ways.filtered(lambda way: bool(way._setup_gaps()))

    def action_ask_way_setup(self):
        """Give the departments of the ways the order cannot be performed with a task to complete their setup, once
        for each way until it is set up. The order's history says who was asked, naming no way."""
        self.check_access("write")
        for order in self:
            ways = order._ways_to_set_up()._ask_setup(order.name)
            if not ways:
                raise UserError(
                    self.env._("Nothing of %s is left to ask: its ways are set up or their setup is asked.", order.name)
                )
            order.message_post(
                body=self.env._(
                    "Asked %s to complete the setup of the order's tests.",
                    format_list(self.env, ways.department_id.mapped("display_name")),
                )
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("The head of department has a task to complete the setup."),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_check_feasibility_again(self):
        """Check a confirmed order's answers again, and keep the reason group and causes only while one is not yes."""
        self.check_access("write")
        for order in self.filtered("confirmation_warning"):
            code, causes = order._feasibility_warning(order._feasibility_answers())
            order.sudo().write({"confirmation_warning": code, "confirmation_warning_causes": causes})
        return True
