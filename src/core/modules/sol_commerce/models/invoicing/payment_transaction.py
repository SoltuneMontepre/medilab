from datetime import timedelta
from math import isfinite
from typing import TYPE_CHECKING

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_PAYMENT,
    MODEL_PAYMENT_REQUEST,
    MODEL_PAYMENT_TRANSACTION,
)
from odoo.addons.sol_commerce.models.invoicing.res_config_settings import DEFAULT_PAYOS_EXPIRY_HOURS
from odoo.addons.sol_laboratory.constants.audit import MASK_PERSONAL
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SCHEDULED_JOB,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_ids

if TYPE_CHECKING:
    from medilab_model_types import Model_payment_transaction as PaymentTransactionBase
else:
    PaymentTransactionBase = object

# How to reach the payer, which the trail keeps only in part.
PERSONAL_FIELDS = frozenset({"partner_email", "partner_phone", "partner_address", "partner_zip", "partner_city"})
PAYOS_DISABLED_MESSAGE = "PayOS is turned off."


# Giao dịch thanh toán
class PaymentTransaction(models.Model, PaymentTransactionBase):
    _name = MODEL_PAYMENT_TRANSACTION
    _inherit = [MODEL_AUDIT_MIXIN, MODEL_PAYMENT_TRANSACTION]

    if not TYPE_CHECKING:
        # Request for which this link or transfer was created.
        payment_request_id = fields.Many2one(MODEL_PAYMENT_REQUEST, ondelete="restrict", index=True, copy=False)
        # Original amount asked by the link before its first transfer changes the transaction amount.
        payos_requested_amount = fields.Monetary(
            string="PayOS requested amount", copy=False, currency_field="currency_id"
        )
        # True after the link stops accepting transfers for MediLab.
        payos_link_closed = fields.Boolean(string="PayOS link closed", copy=False)
        # The bank reference of this transfer. Empty until PayOS reports one.
        payos_bank_reference = fields.Char(string="PayOS bank reference", copy=False, index=True)
        # The PayOS checkout page for the link. Empty until the call succeeds.
        payos_checkout_url = fields.Char(string="PayOS checkout URL", copy=False)
        # When PayOS says the bank transfer happened, stored in UTC.
        payos_transferred_at = fields.Datetime(string="PayOS transferred at", copy=False)
        # PayOS reported this transfer after its Vietnam day was locked.
        recorded_after_lock = fields.Boolean(copy=False)
        # exact, partial or over, from the payment against the invoice.
        payos_settlement = fields.Selection(
            [("exact", "Exact"), ("partial", "Partial"), ("over", "Over")],
            string="PayOS settlement",
            compute="_compute_payos_settlement",
        )

    _payos_transfer_unique = models.Constraint(
        "UNIQUE(payos_bank_reference)",
        "A PayOS bank transfer is recorded once.",
    )

    def _audit_mask(self, field_name):
        if field_name in PERSONAL_FIELDS:
            return MASK_PERSONAL
        return super()._audit_mask(field_name)

    @api.depends(
        "provider_code", "state", "payment_id.exceeds_residual", "payment_id.amount", "invoice_ids.amount_total"
    )
    def _compute_payos_settlement(self):
        for transaction in self:
            payment = transaction.payment_id
            if transaction.provider_code != "payos" or transaction.state != "done" or not payment:
                transaction.payos_settlement = False
            elif payment.exceeds_residual:
                transaction.payos_settlement = "over"
            elif payment.amount < sum(transaction.invoice_ids.mapped("amount_total")):
                transaction.payos_settlement = "partial"
            else:
                transaction.payos_settlement = "exact"

    def _apply_updates(self, payment_data):
        if self.provider_code != "payos":
            return super()._apply_updates(payment_data)
        bank_reference = payment_data.get("bank_reference")
        if bank_reference:
            self.payos_bank_reference = bank_reference
        if payment_data.get("recorded_after_lock"):
            self.recorded_after_lock = True
        if payment_data.get("transferred_at"):
            self.payos_transferred_at = payment_data["transferred_at"]
        if payment_data.get("amount") is not None:
            self.amount = payment_data["amount"]
        if payment_data.get("paid"):
            self._set_done(extra_allowed_states=("cancel",))
        elif payment_data.get("expired"):
            self._set_canceled()
        return None

    def _extract_amount_data(self, payment_data):
        if self.provider_code != "payos":
            return super()._extract_amount_data(payment_data)
        if payment_data.get("amount") is None:
            return None
        return {"amount": payment_data["amount"], "currency_code": self.currency_id.name}

    def _payos_order_code(self):
        self.ensure_one()
        return self.provider_reference or self.reference

    def _payos_expired(self):
        self.ensure_one()
        hours = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("payos_expiry_hours") or DEFAULT_PAYOS_EXPIRY_HOURS
        created_at = self.create_date
        assert created_at is not False
        return fields.Datetime.now() > created_at + timedelta(hours=hours)

    @api.model
    def _payos_apply_webhook(self, data):
        """Record one signed transfer. The payment-request amount is not money received."""
        if not isinstance(data, dict) or str(data.get("code")) != "00":
            return self.browse()
        order_code = str(data.get("orderCode") or "")
        if not order_code:
            return self.browse()
        return self._payos_record_transfers(order_code, [data])

    @api.model
    def _payos_record_transfers(self, order_code, transfers):
        """Record each bank transfer once. The same reference updates nothing a second time."""
        order_code = str(order_code)
        link = self._payos_link(order_code)
        if not link:
            return self.browse()
        link.payment_request_id.order_id._lock_payment_orders()
        self.env[MODEL_ACCOUNT_PAYMENT]._lock_invoices(link.invoice_ids)
        self._payos_lock_order(order_code)
        link = self._payos_link(order_code)
        recorded = self.browse()
        for transfer in transfers:
            recorded |= self._payos_record_one(link, transfer)
        if (
            link.payos_requested_amount
            and not link.payos_link_closed
            and link._payos_received_amount() >= link.payos_requested_amount
        ):
            link.with_context(payment_safe_write=True).payos_link_closed = True
        return recorded

    @api.model
    def _payos_link(self, order_code):
        """The transaction PayOS knows by this order code. A later transfer on its link has its own reference. A
        transaction that ended in error never had a link, so a transfer under its code is another order's."""
        return self.search(
            [("reference", "=", str(order_code)), ("provider_code", "=", "payos"), ("state", "!=", "error")], limit=1
        )

    def _payos_return_status(self, cancelled=False):
        """What the customer coming back from PayOS is told. Only a recorded transfer means the money arrived."""
        if not self:
            return "unknown"
        self.ensure_one()
        if self.state == "done" or self._payos_received_amount():
            return "paid"
        if cancelled or self.state in ("cancel", "error") or self.payos_link_closed:
            return "cancelled"
        return "pending"

    def _payos_record_one(self, link, transfer):
        reference = str(transfer.get("reference") or "").strip()
        amount = transfer.get("amount")
        # A missing reference must not be stored on the link, or the next transfer would look like this one.
        if (
            not reference
            or not isinstance(amount, (int, float))
            or isinstance(amount, bool)
            or not isfinite(amount)
            or amount <= 0
        ):
            return self.browse()
        days = self.env["medilab.reconciliation.day"]
        moment = days._payos_moment(transfer.get("transactionDateTime"))
        locked = bool(moment) and days._day_is_locked(days._vietnam_day(moment))
        values = {
            "paid": True,
            "amount": amount,
            "bank_reference": reference,
            "transferred_at": moment,
            "recorded_after_lock": locked,
        }
        existing = self.search([("payos_bank_reference", "=", reference)], limit=1)
        if existing:
            if existing.state != "done":
                existing.with_context(payment_safe_write=True)._process(values)
            if existing.state == "done" and not existing.payment_id:
                existing._create_online_payment()
            return existing
        if not link.payos_bank_reference:
            target = link
        else:
            try:
                with self.env.cr.savepoint():
                    target = self._payos_extra_transfer(link, reference, amount, locked, moment)
            except IntegrityError:
                return self.search([("payos_bank_reference", "=", reference)], limit=1)
        target.with_context(payment_safe_write=True)._process(values)
        if target.state == "done":
            target._create_online_payment()
        return target

    @api.model
    def _payos_lock_order(self, order_code):
        self.env.cr.execute(
            """
            SELECT payment_transaction.id
            FROM payment_transaction
            JOIN payment_provider ON payment_provider.id = payment_transaction.provider_id
            WHERE payment_provider.code = 'payos'
              AND (payment_transaction.reference = %s OR payment_transaction.provider_reference = %s)
            ORDER BY payment_transaction.id
            FOR UPDATE OF payment_transaction
            """,
            (order_code, order_code),
        )

    def _payos_extra_transfer(self, link, bank_reference, amount, recorded_after_lock, transferred_at):
        # The link keeps the order code. A later transfer is its own transaction so its money is not dropped.
        return self.create(
            {
                "provider_id": link.provider_id.id,
                "payment_method_id": link.payment_method_id.id,
                "reference": bank_reference,
                "provider_reference": link._payos_order_code(),
                "amount": amount,
                "currency_id": link.currency_id.id,
                "partner_id": link.partner_id.id,
                "operation": "online_redirect",
                "payos_bank_reference": bank_reference,
                "payos_transferred_at": transferred_at,
                "recorded_after_lock": recorded_after_lock,
                "invoice_ids": [Command.set(persisted_ids(link.invoice_ids))] if not link.payment_request_id else [],
                "payment_request_id": link.payment_request_id.id,
            }
        )

    def action_payos_checkout(self):
        """Queue the PayOS call that creates the payment link. The return URL does not confirm it."""
        self.ensure_one()
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        if not provider.is_published:
            raise UserError(self.env._(PAYOS_DISABLED_MESSAGE))
        self.env[MODEL_SCHEDULED_JOB].queue("payos.calls", self.reference, document=self)
        return self

    def _payos_abandon_link(self):
        """End a draft whose PayOS link could not be created in error, so the next request for payment starts
        another. PayOS has no link of it and may hold its code for another order, so the link is closed too: no
        transfer is recorded on it and nothing is cancelled at PayOS under its code."""
        stuck = self.filtered(
            lambda tx: tx.provider_code == "payos" and tx.state == "draft" and not tx.payos_checkout_url
        )
        for transaction in stuck.with_context(payment_safe_write=True):
            transaction.payos_link_closed = True
            transaction._set_error(
                self.env._("PayOS could not create the payment link %s", transaction._payos_order_code())
            )
        return stuck

    def _payos_received_amount(self):
        self.ensure_one()
        transfers = self.search(
            [
                ("provider_code", "=", "payos"),
                ("provider_reference", "=", self._payos_order_code()),
                ("payos_bank_reference", "!=", False),
                ("state", "=", "done"),
            ]
        )
        return sum(transfers.mapped("amount"))

    def _payos_close_request_links(self):
        jobs = self.env[MODEL_SCHEDULED_JOB]
        for link in self.filtered(lambda tx: bool(tx.payos_requested_amount) and not tx.payos_link_closed):
            link.with_context(payment_safe_write=True).payos_link_closed = True
            if link.state in ("draft", "pending"):
                link.with_context(payment_safe_write=True)._set_canceled()
            if link._payos_received_amount() < link.payos_requested_amount:
                jobs.queue("payos.cancel", link.reference, document=link)

    @api.model
    def _create_payos_transaction(self, invoice, amount=None):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        order_code = self._payos_next_order_code()
        request = invoice._name == MODEL_PAYMENT_REQUEST
        transaction = self.create(
            {
                "provider_id": provider.id,
                "payment_method_id": method.id,
                "reference": order_code,
                "provider_reference": order_code,
                "amount": invoice.amount_residual if amount is None else amount,
                "currency_id": invoice.currency_id.id,
                "partner_id": invoice.partner_id.id,
                "operation": "online_redirect",
                "invoice_ids": [Command.set(persisted_ids(invoice))] if not request else [],
                "payment_request_id": invoice.id if request else False,
                "payos_requested_amount": amount if request else 0,
            }
        )
        return transaction.action_payos_checkout()

    @api.model
    def portal_start_payos(self, invoice, amount=None):
        """Start PayOS for the customer's invoice. A second click reuses the open link."""
        payments = self.env[MODEL_ACCOUNT_PAYMENT]
        payments._lock_invoices(invoice)
        if not invoice._portal_payos_available():
            raise UserError(self.env._(PAYOS_DISABLED_MESSAGE))
        existing = self.sudo().search(
            [
                ("invoice_ids", "in", invoice.ids),
                ("provider_code", "=", "payos"),
                ("state", "in", ("draft", "pending")),
                ("payment_id", "=", False),
            ],
            limit=1,
        )
        if existing:
            if not payments._amount_omitted(amount):
                requested = payments._validated_collection_amount(invoice, amount)
                if invoice.currency_id.compare_amounts(requested, existing.amount) != 0:
                    raise UserError(self.env._("A payment for this invoice is already pending."))
            return existing
        if invoice.amount_residual <= 0:
            raise UserError(self.env._("This invoice is already paid."))
        amount = payments._validated_collection_amount(invoice, amount)
        return self.sudo()._create_payos_transaction(invoice, amount)

    @api.model
    def _portal_start_request_payos(self, request, amount=None):
        request.order_id._lock_payment_orders()
        request._check_takes_payments()
        if not request.order_id._payment_request_payos_available():
            raise UserError(self.env._(PAYOS_DISABLED_MESSAGE))
        existing = self.sudo().search(
            [
                ("payment_request_id", "=", request.id),
                ("provider_code", "=", "payos"),
                ("payos_requested_amount", ">", 0),
                ("payos_link_closed", "=", False),
                ("state", "in", ("draft", "pending", "done")),
            ],
            limit=1,
        )
        if existing:
            return existing
        amount = self.env[MODEL_ACCOUNT_PAYMENT]._validated_collection_amount(request, amount)
        return self.sudo()._create_payos_transaction(request, amount)

    def _create_online_payment(self):
        """Record the payment PayOS confirmed. Transfers for past requests wait for the accountant."""
        self.ensure_one()
        request = self.payment_request_id
        target = request or self.invoice_ids[:1]
        if self.payment_id or self.state != "done" or not target:
            return self.payment_id
        request.order_id._lock_payment_orders()
        payments = self.env[MODEL_ACCOUNT_PAYMENT].sudo()
        values = {
            **payments._payment_values(target, self.amount, "online"),
            "payment_transaction_id": self.id,
            "received_at": self.payos_transferred_at,
        }
        if request:
            values["memo"] = self.payos_bank_reference
            if request != request.order_id.payment_request_id or request.state == "superseded":
                values["collection_review"] = "previous_request"
            elif not self.payos_transferred_at or (request.deadline and self.payos_transferred_at > request.deadline):
                values["collection_review"] = "late"
        payment = payments.create(values)
        if not payment.collection_review:
            payment.action_post()
        self.with_context(payment_safe_write=True).write(
            {
                "payment_id": payment.id,
                "invoice_ids": [Command.set(persisted_ids(payment.invoice_ids))],
            }
        )
        return payment
