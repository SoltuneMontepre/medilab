from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import STATUS_CLAIMED
from odoo.addons.sol_commerce.constants.settings import CONFIRMATION_REFUSE
from odoo.addons.sol_commerce.models.orders.sale_order_feasibility import ANSWERED_STATES
from odoo.addons.sol_laboratory.constants.feasibility import (
    ANSWER_YES,
    REASON_CANNOT_PERFORM_YET,
    REASON_DATE_PASSED,
    REASON_LAB_DATA_INCOMPLETE,
    REASON_NO_EQUIPMENT,
    REASON_NOT_BEFORE_DATE,
    REASON_ORDER_INCOMPLETE,
    REASON_OVERRUN_UNESTIMATED,
    REASON_SUBCONTRACTOR_UNAVAILABLE,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_METHOD,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_TEST_REQUEST,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderConfirmationFeasibilityBase
else:
    SaleOrderConfirmationFeasibilityBase = object

REASON_GROUPS = [
    (REASON_NO_EQUIPMENT, "No suitable equipment"),
    (REASON_CANNOT_PERFORM_YET, "A test cannot be performed yet"),
    (REASON_SUBCONTRACTOR_UNAVAILABLE, "The subcontractor cannot take a test"),
    (REASON_NOT_BEFORE_DATE, "Cannot finish before the promised date"),
    (REASON_DATE_PASSED, "The promised date has passed"),
    (REASON_ORDER_INCOMPLETE, "The order is incomplete"),
    (REASON_LAB_DATA_INCOMPLETE, "The laboratory's data is incomplete"),
    (REASON_OVERRUN_UNESTIMATED, "A machine is held past its time"),
]
# A subcontractor that expires or is archived after the quotation was sent warns, and never refuses, a confirmation.
WARNING_ONLY_REASONS = (REASON_SUBCONTRACTOR_UNAVAILABLE,)


# Đơn Hàng: confirming an order checks the laboratory's answers again, one order after another, and warns or refuses as
# the administrator set it.
class SaleOrderConfirmationFeasibility(models.Model, SaleOrderConfirmationFeasibilityBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # The reason group of the answer that was not yes when Sales confirmed the order under the warning setting.
        confirmation_warning = fields.Selection(
            REASON_GROUPS, string="Confirmed Despite", readonly=True, copy=False, groups="base.group_user"
        )
        # What exactly kept the laboratory from performing the order when it was confirmed, one sentence a line.
        confirmation_warning_causes = fields.Text(readonly=True, copy=False, groups="base.group_user")

    def _lock_laboratory_departments(self):
        """Lock the departments that test the orders in-house, so that two orders checked at the same time on the same
        work are checked one after the other."""
        ways = self.env[MODEL_PARAMETER_METHOD].sudo()
        for order in self.sudo():
            for _key, way, _sample_type in order._test_items():
                ways |= way
        self.env[MODEL_TEST_REQUEST].sudo()._lock_departments(ways.department_id)

    def _check_feasible_to_confirm(self):
        """Check the order's answers again as it is confirmed. Under the refusing setting an order that is not yes to
        both is not confirmed, and Sales revises the quotation; under the warning setting, or for a subcontractor that
        became unavailable after the quotation was sent, it is, and the order keeps the reason group."""
        self.ensure_one()
        answers = self._feasibility_answers()
        code, causes = self._feasibility_warning(answers)
        if code and self._confirmation_refuses() and code not in WARNING_ONLY_REASONS:
            reason = self.env[MODEL_TEST_REQUEST].sudo()._feasibility_reason_text(code, answers.get("earliest_date"))
            raise UserError(
                self.env._(
                    "%(order)s cannot be confirmed: %(reason)s Revise the quotation with the customer.",
                    order=self.name,
                    reason="\n".join(text for text in (reason, causes) if isinstance(text, str) and text),
                )
            )
        self.sudo().write({"confirmation_warning": code, "confirmation_warning_causes": causes})

    def _feasibility_warning(self, answers):
        """The reason group of the first answer that is not yes, and the causes of Can be performed as Sales reads
        them; False for both when both answers are yes."""
        if answers["can_perform"] != ANSWER_YES:
            return answers["can_perform_reason"], self._causes_text(answers.get("can_perform_causes"))
        if answers["in_time"] != ANSWER_YES:
            return answers["in_time_reason"], False
        return False, False

    def _confirmation_refuses(self):
        """True when confirming refuses an order the laboratory can no longer perform in time."""
        return self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("confirmation_feasibility") == CONFIRMATION_REFUSE

    @api.model
    def _feasibility_review(self):
        """What to review before confirming refuses orders that are no longer feasible, as text: the in-house ways
        customers may order that cannot be performed now, with why; every claimed order whose quotation is sent or
        accepted, with its answers; and the orders confirmed under the warning setting that refusing would have
        stopped. It only reads."""
        ways = (
            self.env[MODEL_PARAMETER_METHOD]
            .sudo()
            .search(
                [("department_id", "!=", False), ("subcontractor_id", "=", False), ("applicability_ids", "!=", False)]
            )
        )
        blocked = [(way, way._unavailable_reasons()) for way in ways.sorted("id")]
        blocked = [(way, reasons) for way, reasons in blocked if reasons]
        lines = [f"In-house ways offered that cannot be performed now: {len(blocked)}"]
        for way, reasons in blocked:
            messages = "; ".join(message for _code, _cause, message in reasons)
            lines.append(f"  {way.display_name} [{way.department_id.display_name}]: {messages}")
        orders = (
            self.sudo()
            .search([("order_status", "=", STATUS_CLAIMED), ("state", "in", ANSWERED_STATES)], order="id")
            ._frozen_by_quotation()
        )
        lines.append(f"Claimed orders with a sent or accepted quotation: {len(orders)}")
        for order in orders:
            answers = order._feasibility_answers()
            lines.append(
                f"  {order.name}: can be performed {answers['can_perform']} {answers['can_perform_reason'] or ''}; "
                f"in time {answers['in_time']} {answers['in_time_reason'] or ''}".rstrip()
            )
        warned = (
            self.sudo()
            .search([("confirmation_warning", "!=", False)], order="id")
            .filtered(lambda order: order.confirmation_warning not in WARNING_ONLY_REASONS)
        )
        lines.append(f"Orders confirmed that refusing would have stopped: {len(warned)}")
        lines += [f"  {order.name}: {order.confirmation_warning}" for order in warned]
        return "\n".join(lines)
