from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import (
    COLLECTION_DAYS,
    COLLECTION_DROP_OFF,
    COLLECTION_FIELDS,
    COLLECTION_METHODS,
    COLLECTION_PICKUP,
    COLLECTION_TIMES,
    STATUS_DRAFT,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_RECEPTION_ACTION
from odoo.addons.sol_laboratory.fields.written_text import WrittenText
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderCollectionBase
else:
    SaleOrderCollectionBase = object


# Đơn Hàng: how the customer wants the samples to reach the laboratory, given when ordering on the portal.
class SaleOrderCollection(models.Model, SaleOrderCollectionBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # Whether the laboratory picks the samples up or the customer brings them.
        collection_method = fields.Selection(COLLECTION_METHODS, string="Collect Samples At", copy=False, tracking=True)
        # Where the customer wants the samples picked up; the customer's address it starts with is in every language.
        collection_address = WrittenText(string="Pickup Address", copy=False, tracking=True, translate=True)
        # The part of the day the customer prefers for the pickup or the drop-off.
        collection_time = fields.Selection(
            COLLECTION_TIMES, string="Collection Time", default="any", copy=False, tracking=True
        )
        # What the customer tells collection staff, such as whom to call at the gate.
        collection_note = fields.Text(string="Collection Note", copy=False, tracking=True)
        # Whether sample collection has started, after which the collection details no longer change on the order.
        collection_locked = fields.Boolean(compute="_compute_collection_locked", compute_sudo=True)

    def _compute_collection_locked(self):
        for order in self:
            order.collection_locked = bool(
                order.state == "cancel"
                or order.has_open_collection
                or (order.test_request_id and not order.expects_samples)
            )

    def _quotation_order_errors(self, lines):
        missing = super()._quotation_order_errors(lines)
        if not self.collection_method:
            missing.append(self.env._("Choose how the samples reach the laboratory."))
        elif self.collection_method == COLLECTION_PICKUP and not (self.collection_address or "").strip():
            missing.append(self.env._("Give the address the samples are picked up from."))
        if not self.expected_collection_date:
            missing.append(self.env._("Give the expected pickup day before sending the quotation."))
        return missing

    def write(self, vals):
        if COLLECTION_FIELDS & set(vals) and self.filtered("collection_locked"):
            raise UserError(
                self.env._("Sample collection has started; change its appointment instead of the order's collection.")
            )
        result = super().write(vals)
        if "collection_method" in vals:
            self._sync_counter_reception()
        return result

    def _sync_counter_reception(self):
        """Keep the counter reception task of a confirmed order's test request in step with its collection method: a
        drop-off waits for the samples at the counter, a pickup does not."""
        for order in self.filtered("test_request_id"):
            request = order.test_request_id
            if order.collection_method == COLLECTION_DROP_OFF:
                request._create_counter_reception_task()
            else:
                self.env[MODEL_TASK]._cancel_for_document(request, SAMPLE_RECEPTION_ACTION)

    def _collection_days(self):
        """The working days the customer can choose for the pickup or the drop-off: from tomorrow to a month ahead."""
        self.ensure_one()
        first = fields.Date.context_today(self) + timedelta(days=1)
        last = first + timedelta(days=COLLECTION_DAYS - 1)
        days_off = set(self._days_off(first, last))
        days = (first + timedelta(days=offset) for offset in range(COLLECTION_DAYS))
        return [day for day in days if day not in days_off]

    def _latest_pickup_day(self):
        """The last day the samples can be picked up for results by the requested date: the day before it; False when
        no date is requested."""
        self.ensure_one()
        return self.requested_date and self.requested_date - timedelta(days=1)

    def _pickup_day_allowed(self, day):
        """Whether the customer can choose the day: a working day within the next month, not after the latest pickup."""
        self.ensure_one()
        latest = self._latest_pickup_day()
        return day in self._collection_days() and not (latest and day > latest)

    def _prefill_collection(self):
        """Start a portal order's collection with what the customer chose on their last order, or else the pickup at
        the customer's address."""
        self.ensure_one()
        order = self.sudo()
        if order.collection_method:
            return
        previous = order.browse()
        if order.customer_id:
            previous = order.search(
                Domain("customer_id", "=", order.customer_id.id)
                & Domain("id", "!=", order.id)
                & Domain("collection_method", "!=", False)
                & Domain("order_status", "!=", STATUS_DRAFT),
                order="id desc",
                limit=1,
            )
        order.write(
            {
                "collection_method": previous.collection_method or COLLECTION_PICKUP,
                "collection_address": order._prefilled_address(previous),
                "collection_time": previous.collection_time or "any",
                "collection_note": previous.collection_note or False,
            }
        )

    def _prefilled_address(self, previous):
        """The pickup address of the customer's last order, or else the customer's address, in every language, so the
        country reads in the customer's language whichever language the order was started in."""
        self.ensure_one()
        if previous.collection_address:
            return in_every_language(self.env, lambda lang: previous.with_context(lang=lang).collection_address)
        customer = self.customer_id
        if not (customer and customer._display_address(without_name=True)):
            return False
        return in_every_language(
            self.env, lambda lang: customer.with_context(lang=lang)._display_address(without_name=True)
        )

    def _save_portal_collection(self, values):
        """Keep the collection details the customer is giving, ignoring what cannot be kept yet."""
        self.ensure_one()
        vals = {}
        if values.get("collection_method") in dict(COLLECTION_METHODS):
            vals["collection_method"] = values["collection_method"]
        if "collection_address" in values:
            address = (values["collection_address"] or "").replace("\r\n", "\n").strip() or False
            # An address sent back as it was shown keeps its other languages.
            if address != ((self.sudo().collection_address or "").strip() or False):
                vals["collection_address"] = address
        if values.get("collection_time") in dict(COLLECTION_TIMES):
            vals["collection_time"] = values["collection_time"]
        if "collection_note" in values:
            vals["collection_note"] = (values["collection_note"] or "").strip() or False
        if "collection_date" in values:
            day = values["collection_date"]
            chosen = fields.Date.to_date(day) if day and day.count("-") == 2 else False
            if not chosen or self._pickup_day_allowed(chosen):
                vals["expected_collection_date"] = chosen
        if vals:
            self.sudo().write(vals)

    def _check_portal_collection(self):
        """Refuse to submit a portal order whose collection is incomplete or whose day cannot be chosen."""
        self.ensure_one()
        order = self.sudo()
        _ = self.env._
        if not order.collection_method:
            raise UserError(_("Choose how the samples reach the laboratory."))
        if order.collection_method == COLLECTION_PICKUP and not order.collection_address:
            raise UserError(_("Give the address the samples are picked up from."))
        day = order.expected_collection_date
        if day and day not in order._collection_days():
            raise UserError(_("Choose a working day within the next month for the samples."))
        if day and not order._pickup_day_allowed(day):
            raise UserError(_("Choose a pickup day before the date you want the results."))
        order._check_requested_date(order.requested_date)

    def _collection_preference_lines(self, env):
        """The customer's wishes for the collection, in the language of the environment, for collection staff."""
        self.ensure_one()
        order = self.sudo()
        lines = []
        if order.collection_method == COLLECTION_DROP_OFF:
            lines.append(env._("The customer brings the samples to the laboratory."))
        if order.collection_time and order.collection_time != "any":
            times = dict(order._fields["collection_time"]._description_selection(env))
            lines.append(env._("Preferred time: %s", times[order.collection_time]))
        if order.collection_note:
            lines.append(env._("Customer note: %s", order.collection_note))
        return lines
