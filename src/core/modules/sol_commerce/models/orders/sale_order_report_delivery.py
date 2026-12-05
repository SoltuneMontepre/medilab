from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderReportDeliveryBase
else:
    SaleOrderReportDeliveryBase = object

# The statuses of the report the customer currently has, sent to them or not.
CURRENT_STATUSES = ("issued", "delivered")


# Đơn Hàng: where the delivery of the order's issued report stands, for Sales, who starts it without reading reports.
class SaleOrderReportDelivery(models.Model, SaleOrderReportDeliveryBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # Number of the order's current issued report.
        report_code = fields.Char(string="Report", compute="_compute_report_delivery", compute_sudo=True)
        # Where the delivery of the current report stands.
        report_delivery_stage = fields.Selection(
            [
                ("waiting", "Waiting for Sales"),
                ("held", "Held for payment"),
                ("pickup", "Waiting for pickup"),
                ("posting", "Posting"),
                ("sent", "Sent"),
            ],
            string="Delivery",
            compute="_compute_report_delivery",
            compute_sudo=True,
            search="_search_report_delivery_stage",
        )
        # When the current report was issued.
        report_issued_at = fields.Datetime(string="Issued At", compute="_compute_report_delivery", compute_sudo=True)
        # Whole days the current report has waited since it was issued, until it is sent.
        report_waiting_days = fields.Integer(
            string="Days Waiting", compute="_compute_report_delivery", compute_sudo=True
        )
        # True while the current report has waited more days than the setting.
        report_delivery_late = fields.Boolean(
            string="Late", compute="_compute_report_delivery", compute_sudo=True, search="_search_report_delivery_late"
        )
        # How the current report reaches the customer.
        report_delivery_method = fields.Selection(
            [("in_person", "In Person"), ("post", "By Post"), ("email", "By Email"), ("other", "Other")],
            string="Delivery Method",
            compute="_compute_report_delivery",
            compute_sudo=True,
        )
        # The contact who receives the current report.
        report_recipient = fields.Char(string="Recipient", compute="_compute_report_delivery", compute_sudo=True)
        # When the customer agreed to collect the current report at the laboratory.
        report_pickup_at = fields.Datetime(
            string="Pickup Appointment", compute="_compute_report_delivery", compute_sudo=True
        )
        # When the delivery of the current report was started.
        report_delivery_started_at = fields.Datetime(
            string="Started At", compute="_compute_report_delivery", compute_sudo=True
        )
        # Who started the delivery of the current report.
        report_delivery_started_by = fields.Char(
            string="Started By", compute="_compute_report_delivery", compute_sudo=True
        )
        # When the current report was delivered.
        report_delivered_at = fields.Datetime(
            string="Delivered At", compute="_compute_report_delivery", compute_sudo=True
        )
        # Who recorded the delivery of the current report.
        report_delivered_by = fields.Char(string="Delivered By", compute="_compute_report_delivery", compute_sudo=True)
        # True when the current user may start the delivery of the current report now.
        can_start_report_delivery = fields.Boolean(compute="_compute_can_start_report_delivery")

    def _current_report(self):
        """The order's issued report its customer currently has, sent or not; empty before issue."""
        self.ensure_one()
        request = self.sudo().test_request_id
        if not request:
            return self.env[MODEL_TEST_REPORT].sudo()
        return (
            self.env[MODEL_TEST_REPORT]
            .sudo()
            .search(
                [("request_id", "=", request.id), ("status", "in", CURRENT_STATUSES)], order="version desc", limit=1
            )
        )

    def _compute_report_delivery(self):
        for order in self:
            report = order._current_report()
            order.report_code = report.code or False
            order.report_delivery_stage = report.delivery_stage or False
            order.report_issued_at = report.issued_at or False
            order.report_waiting_days = report.waiting_days
            order.report_delivery_late = report.delivery_late
            order.report_delivery_method = report.delivery_method or False
            order.report_recipient = report.recipient_id.display_name or False
            order.report_pickup_at = report.pickup_at or False
            order.report_delivery_started_at = report.delivery_started_at or False
            order.report_delivery_started_by = report.delivery_started_by_id.name or False
            order.report_delivered_at = report.delivered_at or False
            order.report_delivered_by = report.delivered_by_id.name or False

    @api.depends_context("uid")
    def _compute_can_start_report_delivery(self):
        for order in self:
            report = order._current_report()
            order.can_start_report_delivery = (
                bool(report)
                and not report._start_delivery_refusal()
                and report.with_env(self.env)._may_start_delivery()
            )

    def _search_report_delivery_stage(self, operator, value):
        if operator not in ("=", "in"):
            return NotImplemented
        stages = {value} if operator == "=" else set(value)
        # Only a sent report is delivered; every other stage is of a report still issued.
        statuses = ["delivered"] if "sent" in stages else []
        if stages - {"sent"}:
            statuses.append("issued")
        reports = self.env[MODEL_TEST_REPORT].sudo().search([("status", "in", statuses)])
        matching = reports.filtered(lambda report: report.delivery_stage in stages)
        return Domain("test_request_id", "in", matching.request_id.ids)

    def _search_report_delivery_late(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            return NotImplemented
        late = self.env[MODEL_TEST_REPORT].sudo().search([("delivery_late", "=", True)])
        domain = Domain("test_request_id", "in", late.request_id.ids)
        return domain if (operator == "=") == value else ~domain

    def action_start_report_delivery(self):
        """Ask how and to whom the order's issued report is delivered, then start its delivery."""
        self.ensure_one()
        report = self._current_report()
        if not report:
            raise UserError(self.env._("Order %s has no issued report to deliver.", self.name))
        return report.with_env(self.env).action_open_delivery_start()
