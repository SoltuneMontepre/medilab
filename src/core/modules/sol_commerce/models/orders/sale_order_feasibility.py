from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_list

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import STATUS_CLAIMED, STATUS_DRAFT, STATUS_SUBMITTED
from odoo.addons.sol_laboratory.constants.feasibility import (
    ANSWER_NO,
    ANSWER_UNKNOWN,
    ANSWER_YES,
    REASON_LAB_DATA_INCOMPLETE,
    REASON_NOT_BEFORE_DATE,
    REASON_ORDER_INCOMPLETE,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_COMMITTED_DATE_CHANGE, MODEL_TEST_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderFeasibilityBase
else:
    SaleOrderFeasibilityBase = object

ANSWERS = [(ANSWER_YES, "Yes"), (ANSWER_NO, "No"), (ANSWER_UNKNOWN, "Not yet assessable")]
# The states of an order whose answers are shown: until it is confirmed.
ANSWERED_STATES = ("draft", "sent")
# The statuses of an order whose answers are shown: until it is confirmed, completed or cancelled, whatever Odoo's state
# of an order brought straight into one of those says.
ANSWERED_STATUSES = (STATUS_DRAFT, STATUS_SUBMITTED, STATUS_CLAIMED)
ANSWER_FIELDS = (
    "can_perform",
    "can_perform_reason",
    "can_perform_causes",
    "in_time",
    "in_time_reason",
    "unmarked_tests",
)


# Đơn Hàng: whether the laboratory can perform the order and finish it by its date, as Sales may see it: the answers
# and reason groups, never a machine, a parameter that blocks it, a tester or a time.
class SaleOrderFeasibility(models.Model, SaleOrderFeasibilityBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # Whether the laboratory can perform every test of the order.
        can_perform = fields.Selection(
            ANSWERS, string="Can Be Performed", compute="_compute_feasibility", groups="base.group_user"
        )
        # What Sales does when the laboratory cannot perform the order, as a reason group.
        can_perform_reason = fields.Char(compute="_compute_feasibility", groups="base.group_user")
        # What exactly keeps the laboratory from performing the order, one sentence a line.
        can_perform_causes = fields.Text(compute="_compute_feasibility", groups="base.group_user")
        # Whether the laboratory can finish every test by the date the order answers for.
        in_time = fields.Selection(ANSWERS, string="In Time", compute="_compute_feasibility", groups="base.group_user")
        # What Sales does when the laboratory cannot finish in time, as a reason group.
        in_time_reason = fields.Char(compute="_compute_feasibility", groups="base.group_user")
        # How many tests print without the accreditation mark or the mark of a registration or designation.
        unmarked_tests = fields.Integer(compute="_compute_feasibility", groups="base.group_user")
        # How many tests of the confirmed order wait for the customer's agreement to a later date.
        waiting_agreement_count = fields.Integer(compute="_compute_waiting_agreement", groups="base.group_user")
        # The day the last of those tests would finish once the customer agrees.
        waiting_agreement_day = fields.Date(compute="_compute_waiting_agreement", groups="base.group_user")

    @api.depends(
        "state",
        "order_status",
        "requested_date",
        "committed_date",
        "expected_collection_date",
        "priority_request",
        "turnaround_days",
        "order_line.parameter_method_id",
        "order_line.sample_id",
        "product_line_ids.product_id",
        "product_line_ids.sample_type_id",
        "product_line_ids.parameter_method_id",
        "test_request_id",
    )
    def _compute_feasibility(self):
        requests = self.env[MODEL_TEST_REQUEST].sudo()
        for order in self:
            answered = order.state in ANSWERED_STATES and order.order_status in ANSWERED_STATUSES
            answers = order._feasibility_answers() if answered else order._changed_date_answers()
            if not answers:
                order.update(dict.fromkeys(ANSWER_FIELDS, False) | {"unmarked_tests": 0})
                continue
            earliest = answers.get("earliest_date")
            reason = answers["can_perform_reason"]
            order.update(
                {
                    "can_perform": answers["can_perform"],
                    "can_perform_reason": order._incomplete()
                    if reason == REASON_ORDER_INCOMPLETE
                    else requests._feasibility_reason_text(reason, earliest),
                    "can_perform_causes": order._causes_text(answers.get("can_perform_causes")),
                    "in_time": answers["in_time"],
                    "in_time_reason": requests._feasibility_reason_text(answers["in_time_reason"], earliest),
                    "unmarked_tests": answers["unmarked"],
                }
            )

    def _causes_text(self, causes):
        """The causes of Can be performed as Sales reads them, one a line; False when there are none."""
        requests = self.env[MODEL_TEST_REQUEST].sudo()
        texts = [requests._feasibility_cause_text(cause) for cause in causes or ()]
        return "\n".join(text for text in texts if isinstance(text, str) and text) or False

    @api.depends("test_request_id")
    def _compute_waiting_agreement(self):
        for order in self:
            request = order.sudo().test_request_id
            order.waiting_agreement_count = request.waiting_agreement_count
            order.waiting_agreement_day = request.waiting_agreement_day

    def _answer_date(self):
        """The date the answers are for: a draft's requested date, or its expected return date when the customer gave
        none or it is an accepted priority order; a sent quotation's expected return date, as it was sent."""
        self.ensure_one()
        draft = self.state == "draft" and self not in self._frozen_by_quotation()
        if draft and self.requested_date and not self.priority:
            return self.requested_date
        return self.committed_date

    def _test_items(self):
        """One item for each test the order brings the laboratory, (sample key, way, sample type): a line ordered in a
        quantity of k is tested on the first k samples of its sample type."""
        self.ensure_one()
        items = []
        for line in self._estimation_lines():
            ordered = line.linked_line_id or line
            for position in range(1, max(int(ordered.product_uom_qty), 1) + 1):
                key = (line.sample_type_id.id, position)
                items += [(key, way, line.sample_type_id) for way in line._resolved_ways()]
        return items

    def _incomplete(self):
        """What keeps the order from being assessed yet, as a sentence for Sales; False when nothing does. The ordered
        parameters and packages count, not the discount or surcharge lines. An expanded package line has its ways on
        its parameter lines, which are counted themselves. Before the quotation is sent, a pickup day that has passed
        counts as none."""
        self.ensure_one()
        lines = self._estimation_lines().filtered(lambda line: not line.display_type and bool(line._parameters()))
        if not lines:
            return self.env._("The order is incomplete: add a parameter or service package.")
        missing = []
        without_type = len(lines.filtered(lambda line: not line.sample_type_id))
        if without_type:
            missing.append(self.env._("a sample type for %s line(s)", without_type))
        without_way = len(
            lines.filtered(
                lambda line: (
                    bool(line.sample_type_id)
                    and not (line._package_of() and line._package_parts())
                    and not line._resolved_ways()
                )
            )
        )
        if without_way:
            missing.append(self.env._("a way of testing for %s line(s)", without_way))
        day = self.expected_collection_date
        if not day or (self.state == "draft" and day < fields.Date.context_today(self)):
            missing.append(self.env._("the pickup day"))
        if not missing:
            return False
        return self.env._("The order is incomplete: choose %s.", format_list(self.env, missing))

    def _changed_date_answers(self):
        """In time for a confirmed order whose expected return date changed: no while a test of its request is at risk
        of missing it; None for any other confirmed order. It never refuses anything."""
        self.ensure_one()
        request = self.sudo().test_request_id
        changes = self.env[MODEL_COMMITTED_DATE_CHANGE].sudo()
        if not request or not changes.search_count([("request_id", "=", request.id)], limit=1):
            return None
        late = any(request.sample_ids.test_ids.mapped("at_risk"))
        return {
            "can_perform": False,
            "can_perform_reason": False,
            "in_time": ANSWER_NO if late else ANSWER_YES,
            "in_time_reason": REASON_NOT_BEFORE_DATE if late else False,
            "earliest_date": False,
            "unmarked": 0,
        }

    def _feasibility_answers(self):
        """The order's answers from the laboratory's feasibility check, read as superuser."""
        self.ensure_one()
        unknown = {"can_perform": ANSWER_UNKNOWN, "in_time": ANSWER_UNKNOWN, "earliest_date": False, "unmarked": 0}
        if self._incomplete():
            return unknown | {"can_perform_reason": REASON_ORDER_INCOMPLETE, "in_time_reason": False}
        if self.turnaround_missing:
            return unknown | {
                "can_perform": ANSWER_YES,
                "can_perform_reason": False,
                "in_time_reason": REASON_LAB_DATA_INCOMPLETE,
            }
        order = self.sudo()
        urgent = bool(order.priority)
        start = order._collection_start(order.expected_collection_date) if urgent else order._estimate_start()
        # A draft is placed as its estimate is; a sent quotation as the plan will place it, by its expected return date.
        order_date = order.committed_date if order in order._frozen_by_quotation() or urgent else False
        return (
            self.env[MODEL_TEST_REQUEST]
            .sudo()
            ._feasibility(
                order._test_items(),
                start,
                order._answer_date(),
                urgent=urgent,
                exclude=order.test_request_id,
                order_date=order_date,
            )
        )
