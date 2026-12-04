from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools.misc import format_date

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST
from odoo.addons.sol_laboratory.services.date_formats import day_month_format

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderReturnTimelineBase
else:
    SaleOrderReturnTimelineBase = object

# The most days the timeline draws, so a far requested date does not stretch it.
TIMELINE_MAX_DAYS = 45


# Đơn Hàng: how the expected return date is reached, day by day, while Sales prepares the quotation.
class SaleOrderReturnTimeline(models.Model, SaleOrderReturnTimelineBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # The days from the sample pickup to the expected return date, with the customer's and the earliest priority
        # dates, which the Timeline tab draws.
        return_timeline = fields.Json(compute="_compute_return_timeline")

    @api.depends(
        "expected_collection_date",
        "turnaround_days",
        "order_line.parameter_method_id",
        "product_line_ids.product_id",
        "product_line_ids.sample_type_id",
        "product_line_ids.parameter_method_id",
        "committed_date",
        "requested_date",
        "priority_request",
        "priority_earliest_date",
        "state",
    )
    def _compute_return_timeline(self):
        for order in self:
            estimate = order.state in ("draft", "sent") and order._return_estimate()
            order.return_timeline = order._return_timeline_data(estimate) if estimate and estimate["date"] else False

    def _return_timeline_data(self, estimate):
        """The timeline's dates and its days, each with its labels and whether the laboratory works on it."""
        self.ensure_one()
        start = estimate["start"]
        expected = self.committed_date or estimate["date"]
        testing = estimate.get("testing") or False
        earliest = self.priority_request == "requested" and self.priority_earliest_date
        last = max(day for day in (expected, self.requested_date, earliest, testing) if day)
        last = min(last, start + timedelta(days=TIMELINE_MAX_DAYS - 1))
        tests = self.env[MODEL_SAMPLE_TEST]
        day_month = day_month_format(self.env)
        days = []
        day = start
        while day <= last:
            days.append(
                {
                    "date": fields.Date.to_string(day),
                    "weekday": format_date(self.env, day, date_format="EEE"),
                    "label": format_date(self.env, day, date_format=day_month),
                    "working": tests._is_working_day(tests._end_of_day(day)),
                }
            )
            day += timedelta(days=1)

        def iso(value):
            return fields.Date.to_string(value) if value else False

        return {
            "pickup": bool(self.expected_collection_date),
            "start": iso(start),
            "testing": iso(testing),
            "margin": estimate.get("margin") or 0,
            "turnaround": self.turnaround_days if estimate.get("turnaround") else 0,
            "expected": iso(expected),
            "requested": iso(self.requested_date),
            "earliest": iso(earliest),
            "days": days,
        }
