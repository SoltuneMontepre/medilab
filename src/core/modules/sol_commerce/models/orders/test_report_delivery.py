from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.tasks import START_DELIVERY_ACTION
from odoo.addons.sol_laboratory.models.tasks.task import TASK_ACTION_CONTEXT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportDeliveryBase
else:
    TestReportDeliveryBase = object


# Phiếu Kết Quả: the salesperson of the order starts the delivery of its issued report, once the order is paid in full
# or on credit; the laboratory does not.
class TestReportDelivery(models.Model, TestReportDeliveryBase):
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        delivery_stage = fields.Selection(selection_add=[("held", "Held for Payment"), ("pickup",)])

    def _compute_delivery_stage(self):
        super()._compute_delivery_stage()
        for report in self.filtered(lambda item: item.delivery_stage == "waiting" and item.withheld_for_payment):
            report.delivery_stage = "held"

    def _compute_can_record_delivery(self):
        super()._compute_can_record_delivery()
        for report in self.filtered("withheld_for_payment"):
            report.can_record_delivery = False

    def _may_start_delivery(self):
        """Only whoever may act on the report's order starts its delivery; the laboratory only issues it."""
        order = self.sudo().request_id._sale_order()
        if not order:
            return super()._may_start_delivery()
        return order.with_env(self.env)._can_edit()

    def _start_delivery_refusal(self):
        refusal = super()._start_delivery_refusal()
        report = self.sudo()
        if refusal or not report.withheld_for_payment:
            return refusal
        return self.env._(
            "%(report)s is sent once order %(order)s is paid in full.",
            report=report.code,
            order=report.withheld_order_name,
        )

    def _delivery_task_assignee(self):
        order = self.sudo().request_id._sale_order()
        return order._salesperson_person() if order else super()._delivery_task_assignee()

    def _delivery_notice_document(self):
        return self.sudo().request_id._sale_order() or super()._delivery_notice_document()

    def _get_task_action(self, action):
        """Sales starts the delivery on the order, which they open without reading reports."""
        self.ensure_one()
        order = self.sudo().request_id._sale_order()
        if action == START_DELIVERY_ACTION and order:
            return order._get_records_action()
        return self._get_records_action(context={TASK_ACTION_CONTEXT: action})
