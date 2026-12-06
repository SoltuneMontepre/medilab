from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools.misc import format_date

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.models.testing.machine_booking import HORIZON_DAYS

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderPreemptionBase
else:
    SaleOrderPreemptionBase = object


# Đơn Hàng: the tests of a confirmed order that lost their booking to higher-priority work and cannot finish by the
# expected return date, as Sales may see them: how many, and the earliest return date, never a machine, tester,
# parameter or time of day.
class SaleOrderPreemption(models.Model, SaleOrderPreemptionBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # How many tests of the order were displaced for priority work and cannot finish by the expected return date.
        preempted_test_count = fields.Integer(compute="_compute_preempted", groups="base.group_user")
        # The earliest return date the laboratory can give for those tests.
        preempted_earliest_date = fields.Date(compute="_compute_preempted", groups="base.group_user")
        # Why no earliest return date shows: none is feasible within the planning horizon.
        preempted_no_date_note = fields.Char(compute="_compute_preempted", groups="base.group_user")

    @api.depends("test_request_id")
    def _compute_preempted(self):
        for order in self:
            request = order.sudo().test_request_id
            order.preempted_test_count = request.preempted_test_count
            order.preempted_earliest_date = request.preempted_earliest_date
            order.preempted_no_date_note = (
                self.env._("The laboratory finds no feasible return date within the next %s days.", HORIZON_DAYS)
                if request.preempted_test_count and not request.preempted_earliest_date
                else False
            )

    def _preempted_notice(self, env, tests, request):
        """The salesperson's notice, in the language of env, that tests of the order lost their booking to priority work
        and cannot finish by the expected return date, with the earliest return date the laboratory can give."""
        self.ensure_one()
        notice = env._(
            "%(count)s tests of order %(order)s were displaced for priority work and cannot finish by the expected "
            "return date %(date)s.",
            count=len(tests),
            order=self.name,
            date=format_date(env, request.committed_date),
        )
        earliest = request._earliest_return_of(tests)
        if earliest:
            follow_up = env._(
                "The earliest feasible return date is %s. Agree a later date with the customer.",
                format_date(env, earliest),
            )
        else:
            follow_up = env._(
                "The laboratory finds no feasible return date within the next %s days. Agree a later date with the "
                "customer.",
                HORIZON_DAYS,
            )
        return f"{notice} {follow_up}"
