import re
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import requests

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from .invoicing_case import InvoicingCase, post_legacy_advance_invoice
from odoo.addons.sol_commerce.services.payos_client import PayosClient
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_SCHEDULED_JOB, MODEL_TASK
from odoo.addons.sol_laboratory.services.record_id import persisted_ids
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.audit_case import AuditLookup

PAID_STATES = ("partial", "in_payment", "paid")


@tagged("post_install", "-at_install")
class TestPayments(InvoicingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.invoice = post_legacy_advance_invoice(cls.order)

    def pay(self, amount, method="bank_transfer"):
        return self.env["account.payment"].create_pending_payment(self.invoice, amount, method)

    def test_a_notice_about_a_payment_opens_its_invoice(self):
        payment = self.pay(1_000_000)

        self.assertEqual(payment._portal_notice_url(), f"/my/invoices/{self.invoice.id}")
        self.assertIsNone(self.env["account.payment"].new({})._portal_notice_url())

    def test_pending_amount_follows_drafts_and_drops_confirmed_and_rejected_payments(self):
        cash = self.pay(1_000_000, "cash")
        transfer = self.pay(500_000)
        order = self.invoice.order_id

        self.assertEqual(order.pending_amount, 1_500_000)
        self.assertEqual(order.payment_status, "not_paid")
        cash.action_post()
        self.assertEqual(order.pending_amount, 500_000)
        self.assertEqual(order.payment_status, "partial")
        transfer.rejection_reason = "Not received"
        transfer.action_reject_payment()
        self.assertEqual(order.pending_amount, 0)

    def test_a_new_payment_cannot_exceed_the_residual_and_a_received_transfer_is_kept(self):
        with self.assertRaises(UserError):
            self.pay(self.invoice.amount_residual + 1)
        self.env.ref("sol_commerce.payment_provider_payos").is_published = True
        self.env.ref("sol_commerce.payment_method_payos_qr").active = True
        with self.assertRaises(UserError):
            self.env["payment.transaction"].portal_start_payos(self.invoice, self.invoice.amount_residual + 1)
        link = self.env["payment.transaction"].portal_start_payos(self.invoice, 1_000_000)
        self.assertEqual(link.amount, 1_000_000)
        with self.assertRaises(UserError):
            self.env["payment.transaction"].portal_start_payos(self.invoice, 2_000_000)
        self.assertEqual(self.env["payment.transaction"].portal_start_payos(self.invoice, 1_000_000), link)

    def test_registering_a_payment_cannot_exceed_what_is_owed(self):
        context = {"active_model": "account.move", "active_ids": self.invoice.ids}
        register = self.env["account.payment.register"].with_context(**context)
        owed = self.invoice.amount_residual

        with self.assertRaisesRegex(UserError, "more than the amount still owed"):
            register.create({"amount": owed + 1}).action_create_payments()
        self.assertEqual(self.invoice.payment_state, "not_paid")
        register.create({"amount": owed}).action_create_payments()
        self.assertIn(self.invoice.payment_state, ("in_payment", "paid"))

    def test_an_empty_reconciliation_day_prints_zero_totals(self):
        day = self.env["medilab.reconciliation.day"].create({"day": "2020-06-01"})

        html = self.env["ir.actions.report"]._render_qweb_html("sol_commerce.report_reconciliation_day", day.ids)[0]

        self.assertEqual((day.transfer_total, day.payment_total, day.difference_total), (0, 0, 0))
        self.assertIn(b"medilab_reconciliation_day", html)
        self.assertIn(b"2020", html)
        self.assertIn(b"Open", html)

    def test_a_draft_payment_leaves_the_invoice_unpaid(self):
        payment = self.pay(1_000_000)

        self.assertEqual(payment.state, "draft")
        self.assertEqual(self.invoice.payment_state, "not_paid")
        self.assertEqual(self.invoice.amount_residual, 5_000_000)

    def test_the_accountant_confirms_a_partial_payment(self):
        payment = self.pay(1_000_000)
        payment.action_post()

        self.assertEqual(self.invoice.amount_residual, 4_000_000)
        self.assertIn(self.invoice.payment_state, PAID_STATES)
        self.assertTrue(payment.name and payment.name != "/")
        self.assertEqual(payment.reviewed_by_id, self.env.user)

    def test_cash_and_a_second_transfer_cannot_pass_what_is_owed(self):
        with self.assertRaises(UserError):
            self.pay(self.invoice.amount_residual + 1, "cash")

        first = self.pay(self.invoice.amount_residual)
        second = self.pay(self.invoice.amount_residual)
        first.action_post()
        with self.assertRaises(UserError):
            second.action_post()

    def test_rejecting_a_draft_gives_the_salesperson_a_follow_up_and_leaves_the_invoice(self):
        salesperson = self.env[MODEL_PERSON].create({"name": "Nguyen Thi Thu", "login": "payments.sales"})
        order = self.invoice.order_id
        order.user_id = salesperson.user_id
        payment = self.pay(1_000_000)
        payment.rejection_reason = "The transfer never arrived"
        payment.action_reject_payment()

        self.assertEqual(payment.state, "canceled")
        self.assertEqual(self.invoice.payment_state, "not_paid")
        self.assertFalse(
            self.env["mail.activity"].search([("res_model", "=", payment._name), ("res_id", "=", payment.id)])
        )
        task = self.env[MODEL_TASK].search(
            [("document_model", "=", order._name), ("document_id", "=", order.id), ("action", "=", "record_payment")]
        )
        self.assertEqual((task.assignee_id, task.status), (salesperson, "assigned"))
        self.assertIn("never arrived", str(task.note or ""))
        told = self.env["mail.message"].search([("notification_key", "=like", f"task:{task.id}:assigned:%")])
        self.assertIn(salesperson.user_id.partner_id, told.notification_ids.res_partner_id)

        self.pay(1_000_000)

        self.assertEqual(task.status, "done")

    def test_rejecting_a_payment_of_a_paid_invoice_gives_no_follow_up(self):
        paid = self.pay(self.invoice.amount_residual)
        duplicate = self.pay(self.invoice.amount_residual)
        paid.action_post()
        duplicate.rejection_reason = "The first transfer already paid it"
        duplicate.action_reject_payment()

        order = self.invoice.order_id
        self.assertFalse(
            self.env[MODEL_TASK].search(
                [
                    ("document_model", "=", order._name),
                    ("document_id", "=", order.id),
                    ("action", "=", "record_payment"),
                ]
            )
        )

    def test_a_rejection_that_left_an_activity_gets_its_follow_up_once(self):
        payment = self.pay(1_000_000)
        payment.rejection_reason = "Not received"
        payment.action_reject_payment()
        order = self.invoice.order_id
        follow_ups = [
            ("document_model", "=", order._name),
            ("document_id", "=", order.id),
            ("action", "=", "record_payment"),
        ]
        self.env[MODEL_TASK].search(follow_ups).status = "cancelled"
        activity = self.env["mail.activity"].create(
            {
                "res_model_id": self.env["ir.model"]._get(payment._name).id,
                "res_id": payment.id,
                "user_id": self.env.user.id,
                "summary": "Payment rejected",
                "activity_type_id": self.env.ref("mail.mail_activity_data_todo").id,
            }
        )

        payments = self.env["account.payment"]
        payments._follow_up_rejected_payments()
        payments._follow_up_rejected_payments()

        self.assertFalse(activity.exists())
        self.assertEqual(len(self.env[MODEL_TASK].search([*follow_ups, ("status", "!=", "cancelled")])), 1)

    def test_a_rejection_followed_by_a_new_payment_needs_no_follow_up(self):
        payment = self.pay(1_000_000)
        payment.rejection_reason = "Not received"
        payment.action_reject_payment()
        # The records of a test share the time of its transaction, so the rejection is moved before the new payment.
        payment.reviewed_at = fields.Datetime.now() - timedelta(hours=1)
        order = self.invoice.order_id
        follow_ups = [
            ("document_model", "=", order._name),
            ("document_id", "=", order.id),
            ("action", "=", "record_payment"),
        ]
        self.env[MODEL_TASK].search(follow_ups).status = "cancelled"
        self.pay(1_000_000)

        self.env["account.payment"]._follow_up_rejected_payments()

        self.assertFalse(self.env[MODEL_TASK].search([*follow_ups, ("status", "!=", "cancelled")]))

    def test_a_clerk_cannot_confirm_a_payment(self):
        payment = self.pay(1_000_000)
        clerk = self.env["res.users"].create(
            {
                "name": "Clerk",
                "login": "payment.clerk",
                "group_ids": [Command.set(persisted_ids(self.env.ref("base.group_user")))],
            }
        )

        with self.assertRaises(AccessError):
            payment.with_user(clerk).action_post()

    def test_a_payos_amount_above_the_residual_is_flagged_on_the_payment(self):
        self.env.ref("sol_commerce.payment_provider_payos").is_published = True
        self.env.ref("sol_commerce.payment_method_payos_qr").active = True
        transaction = self.env["payment.transaction"]._create_payos_transaction(self.invoice)
        transaction.with_context(payment_safe_write=True).write({"amount": self.invoice.amount_residual + 1_000})
        transaction.with_context(payment_safe_write=True)._set_done()

        payment = transaction._create_online_payment()

        self.assertTrue(payment.exceeds_residual)
        self.assertEqual(payment.method, "online")
        self.assertEqual(payment.amount, self.invoice.amount_total + 1_000)
        self.assertIn(self.invoice.payment_state, PAID_STATES)

    def test_a_payos_payment_tells_the_salesperson_it_needs_no_review(self):
        self.env.ref("sol_commerce.payment_provider_payos").is_published = True
        self.env.ref("sol_commerce.payment_method_payos_qr").active = True
        transaction = self.env["payment.transaction"]._create_payos_transaction(self.invoice)
        transaction.with_context(payment_safe_write=True)._set_done()

        transaction._create_online_payment()

        order = self.invoice.order_id
        self.assertTrue(order.message_ids.filtered(lambda message: "PayOS" in (message.body or "")))

    def test_the_receipt_names_the_collection_method(self):
        payment = self.pay(1_000_000, "cash")
        payment.action_post()

        html = self.env["ir.actions.report"]._render_qweb_html("account.action_report_payment_receipt", payment.ids)[0]

        self.assertIn(b"medilab_payment_method", html)
        self.assertIn(assert_instance(payment.name, str).encode(), html)

    def test_the_invoice_pdf_uses_the_localisation_qr(self):
        invoice_report = self.env.ref("account.report_invoice_document").arch_db
        laboratory = self.env.ref("sol_commerce.report_invoice_document_laboratory").arch_db

        self.assertIn("_generate_qr_code", (invoice_report or ""))
        self.assertNotIn("qr", assert_instance(laboratory, str).lower())

    def test_a_missing_payos_payment_is_posted_from_the_day_and_the_day_then_locks(self):
        self.env.ref("sol_commerce.payment_provider_payos").is_published = True
        self.env.ref("sol_commerce.payment_method_payos_qr").active = True
        transaction = self.env["payment.transaction"]._create_payos_transaction(self.invoice)
        moment = fields.Datetime.now()
        transaction.with_context(payment_safe_write=True).write({"payos_transferred_at": moment})
        transaction.with_context(payment_safe_write=True)._set_done()
        day = self.env["medilab.reconciliation.day"].create(
            {"day": self.env["medilab.reconciliation.day"]._vietnam_day(moment)}
        )

        self.assertIn(transaction, day.transaction_ids)
        self.assertEqual(day.missing_payment_count, 1)
        with self.assertRaises(UserError):
            day.action_lock()
        day.action_post_missing_payments()
        self.assertTrue(transaction.payment_id)
        self.assertEqual(day.missing_payment_count, 0)

        day.action_lock()
        html = self.env["ir.actions.report"]._render_qweb_html("sol_commerce.report_reconciliation_day", day.ids)[0]
        self.assertIn(b"medilab_transfer_total", html)
        self.assertEqual(day.transfer_total, transaction.amount)
        self.assertEqual(day.payment_total, transaction.payment_id.amount)
        self.assertEqual(day.difference_total, 0)
        self.assertIn(b"Locked", html)
        with self.assertRaises(UserError):
            transaction.payment_id.write({"amount": 1})
        with self.assertRaises(UserError):
            day.write({"status": "open"})

    def test_an_overpayment_blocks_the_lock_until_it_is_acknowledged(self):
        self.env.ref("sol_commerce.payment_provider_payos").is_published = True
        self.env.ref("sol_commerce.payment_method_payos_qr").active = True
        transaction = self.env["payment.transaction"]._create_payos_transaction(self.invoice)
        paid = self.invoice.amount_total + 1
        self.env["payment.transaction"]._payos_apply_webhook(
            {
                "orderCode": int(transaction.reference),
                "amount": paid,
                "code": "00",
                "reference": "FT-LOCK-OVER",
                "transactionDateTime": "2026-10-12 11:00:00",
            }
        )
        day = self.env["medilab.reconciliation.day"].create({"day": "2026-10-12"})

        self.assertTrue(transaction.payment_id.exceeds_residual)
        self.assertEqual(transaction.payment_id.amount, paid)
        self.assertGreater(day.mismatch_count, 0)
        with self.assertRaises(UserError):
            day.action_lock()
        self._accept_differences(day, "Settled outside PayOS")
        day.action_lock()
        self.assertEqual(day.status, "locked")
        self.assertEqual(transaction.payment_id.amount, paid)

    def _accept_differences(self, day, note):
        self.env["medilab.reconciliation.difference.accept"].create({"day_id": day.id, "note": note}).action_accept()
        transactions = day.transaction_ids.filtered("difference_accepted_at")
        self.assertTrue(transactions)
        self.assertEqual(set(transactions.mapped("difference_note")), {note})
        self.assertEqual(transactions.difference_accepted_by_id, self.env.user)
        day.invalidate_recordset()
        self.assertEqual(day.unaccepted_count, 0)

    def _payos_receipt_after_the_deadline(self):
        attachment = self.env["ir.attachment"].create({"name": "Quotation", "type": "binary"})
        quotation = self.env["medilab.quotation"].create(
            {"order_id": self.order.id, "amount_total": 5_000_000, "attachment_id": attachment.id}
        )
        request = self.env["medilab.payment.request"].create(
            {
                "order_id": self.order.id,
                "quotation_id": quotation.id,
                "kind": "advance",
                "amount": 2_000_000,
                "deadline": "2020-06-03 04:00:00",
            }
        )
        self.order.payment_request_id = request
        self.env.ref("sol_commerce.payment_provider_payos").is_published = True
        self.env.ref("sol_commerce.payment_method_payos_qr").active = True
        transactions = self.env["payment.transaction"]
        link = transactions._create_payos_transaction(request, 1_000_000)
        receipt = transactions._payos_apply_webhook(
            {
                "orderCode": int(link.reference),
                "amount": 1_000_000,
                "code": "00",
                "reference": "FT-AFTER-DEADLINE",
                "transactionDateTime": "2020-06-03 12:00:00",
            }
        )
        day = self.env["medilab.reconciliation.day"].create({"day": "2020-06-03"})
        self.assertEqual(receipt.payment_id.collection_review, "late")
        self.assertEqual(receipt.payment_id.state, "draft")
        return day, receipt

    def test_a_draft_payos_receipt_blocks_the_day_lock_until_confirmed(self):
        day, receipt = self._payos_receipt_after_the_deadline()
        draft = receipt.payment_id

        self.assertEqual(day.missing_payment_count, 0)
        day.action_post_missing_payments()
        self.assertEqual(receipt.payment_id, draft)
        self.assertEqual(draft.state, "draft")
        self.assertEqual(day.review_count, 1)
        with self.assertRaises(UserError):
            day.action_lock()
        self.assertEqual(day.status, "open")

        receipt.payment_request_id.deadline = datetime(2020, 6, 3, 6)
        draft.action_post()
        day.action_lock()

        self.assertEqual(day.status, "locked")
        self.assertEqual((day.transfer_total, day.payment_total, day.difference_total), (1_000_000, 1_000_000, 0))

    def test_a_rejected_payos_receipt_leaves_an_acknowledgeable_difference(self):
        day, receipt = self._payos_receipt_after_the_deadline()

        self.assertEqual((day.transfer_total, day.payment_total, day.difference_total), (1_000_000, 0, 1_000_000))
        receipt.payment_id.rejection_reason = "Requires separate settlement"
        receipt.payment_id.action_reject_payment()
        with self.assertRaises(UserError):
            day.action_lock()
        self.assertEqual(day.missing_payment_count, 0)
        self.assertEqual(day.mismatch_count, 1)
        self.assertEqual((day.transfer_total, day.payment_total, day.difference_total), (1_000_000, 0, 1_000_000))

        self._accept_differences(day, "Settled outside PayOS")
        day.action_lock()
        self.assertEqual(day.status, "locked")

    def test_payos_after_the_lock_is_stored_as_recorded_after_the_lock(self):
        self.env.ref("sol_commerce.payment_provider_payos").is_published = True
        self.env.ref("sol_commerce.payment_method_payos_qr").active = True
        transaction = self.env["payment.transaction"]._create_payos_transaction(self.invoice)
        days = self.env["medilab.reconciliation.day"]
        moment = fields.Datetime.now()
        day = days.create({"day": days._vietnam_day(moment)})
        day.action_lock()
        local = days._vietnam_day(moment).strftime("%Y-%m-%d")

        confirmed = self.env["payment.transaction"]._payos_apply_webhook(
            {
                "orderCode": int(transaction.reference),
                "amount": 1_000_000,
                "code": "00",
                "reference": "FT-LATE",
                "transactionDateTime": f"{local} 15:00:00",
            }
        )

        self.assertEqual(confirmed, transaction)
        self.assertTrue(transaction.recorded_after_lock)
        self.assertEqual(transaction.state, "done")
        self.assertTrue(transaction.payment_id)

    def test_an_overdue_reminder_is_queued_once(self):
        invoice = self.order.copy()
        self.confirm_sale(invoice)
        invoice = invoice.create_final_invoice()
        invoice.action_post()
        state = invoice.payment_state
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        invoice.invoice_date_due = today - timedelta(days=1)
        item = self.env[MODEL_SCHEDULED_JOB].queue("overdue.reminders", invoice.name, document=invoice)

        item.job_id._handle_overdue_reminders(item)
        item.job_id._handle_overdue_reminders(item)

        self.assertEqual(invoice.payment_state, state)
        self.assertEqual(
            self.env["mail.message"].search_count(
                [("notification_key", "=", f"invoice:{invoice.id}:overdue:{today.isoformat()}")]
            ),
            1,
        )

    def test_payment_entry_onchange_fills_customer_amount_memo_and_journal(self):
        payment = self.env["account.payment"].new({"invoice_ids": [Command.set(self.invoice.ids)], "method": "cash"})
        payment._onchange_invoice_ids()

        self.assertEqual(payment.partner_id, self.invoice.partner_id)
        self.assertEqual(payment.amount, self.invoice.amount_residual)
        self.assertEqual(payment.memo, self.invoice.name)
        self.assertEqual(payment.journal_id.type, "cash")

        empty = self.env["account.payment"].new({"method": "bank_transfer"})
        empty._onchange_invoice_ids()
        empty._onchange_payment_request_id()
        self.assertEqual(empty.journal_id.type, "bank")

        attachment = self.env["ir.attachment"].create({"name": "Quotation", "type": "binary"})
        quotation = self.env["medilab.quotation"].create(
            {"order_id": self.order.id, "amount_total": 5_000_000, "attachment_id": attachment.id}
        )
        request = self.env["medilab.payment.request"].create(
            {"order_id": self.order.id, "quotation_id": quotation.id, "kind": "advance", "amount": 2_000_000}
        )
        self.assertEqual(request.display_name, request.quotation_id.display_name)
        self.assertIn(
            request, self.env["medilab.payment.request"].search([("display_name", "=", request.display_name)])
        )
        req_payment = self.env["account.payment"].new({"payment_request_id": request.id})
        req_payment._onchange_payment_request_id()
        self.assertEqual(req_payment.partner_id, request.partner_id)
        self.assertEqual(req_payment.memo, request.quotation_id.code)

    def test_payment_reject_wizard_rejects_the_draft_payment(self):
        payment = self.pay(1_000_000)
        action = payment.action_open_payment_rejection()
        wizards = self.env["medilab.payment.reject"].with_context(**action["context"])
        wizard = wizards.create({"reason": "Duplicate entry"})

        result = wizard.action_reject()

        self.assertEqual(result["type"], "ir.actions.act_window_close")
        self.assertEqual(payment.state, "canceled")
        self.assertEqual(payment.rejection_reason, "Duplicate entry")

    def test_reconciliation_day_actions_and_difference_accept_guards(self):
        day = self.env["medilab.reconciliation.day"].create({"day": "2020-06-02"})
        open_action = day.with_context(reconciliation_state="matched").action_open_transactions()
        self.assertEqual(open_action["res_model"], "payment.transaction")
        accept_action = day.action_accept_differences()
        self.assertEqual(accept_action["res_model"], "medilab.reconciliation.difference.accept")

        wizard = self.env["medilab.reconciliation.difference.accept"].create({"day_id": day.id, "note": "Rounding"})
        with self.assertRaises(UserError):
            wizard.action_accept()

        day.action_lock()
        with self.assertRaises(UserError):
            wizard.action_accept()


@tagged("post_install", "-at_install")
class TestPaymentPortal(AuditLookup, InvoicingCase, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.invoice = post_legacy_advance_invoice(cls.order)
        private_order = cls.order.copy()
        cls.confirm_sale(private_order)
        cls.private_invoice = post_legacy_advance_invoice(private_order)
        cls.customer = cls.portal_user("payer.customer", cls.partner)
        cls.other = cls.portal_user("payer.other", cls.env["res.partner"].create({"name": "Other customer"}))

    def test_a_customer_pays_the_whole_amount_still_owed_whatever_amount_is_posted(self):
        self.authenticate(self.customer.login, self.customer.login)
        token = self.csrf_token()
        owed = self.invoice.amount_residual

        refused = self.url_open(f"/my/invoices/{self.invoice.id}/pay", data={"amount": "1"}, allow_redirects=False)
        self.assertEqual(refused.status_code, 400)
        self.assertFalse(
            self.env["account.payment"].search(
                [("invoice_ids", "in", self.invoice.id), ("method", "=", "bank_transfer")]
            )
        )

        response = self.url_open(
            f"/my/invoices/{self.invoice.id}/pay",
            data={"csrf_token": token, "method": "bank_transfer", "amount": "1000"},
            allow_redirects=False,
        )
        again = self.url_open(
            f"/my/invoices/{self.invoice.id}/pay",
            data={"csrf_token": token, "method": "bank_transfer", "amount": "9"},
            allow_redirects=False,
        )

        self.assertIn(response.status_code, (301, 302, 303))
        self.assertIn(again.status_code, (301, 302, 303))
        payment = self.env["account.payment"].search(
            [("invoice_ids", "in", self.invoice.id), ("method", "=", "bank_transfer")]
        )
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.amount, owed)
        self.assertEqual(payment.state, "draft")
        self.assertEqual(self.invoice.order_id.pending_amount, owed)
        task = self.env["medilab.task"].search(
            [("document_model", "=", "account.payment"), ("document_id", "=", payment.id)]
        )
        self.assertEqual(task.type_id.code, "payment_review")

        payment.action_post()

        self.assertEqual(task.status, "done")

    def test_a_posted_amount_above_the_residual_still_pays_only_the_residual(self):
        self.authenticate(self.customer.login, self.customer.login)
        owed = self.invoice.amount_residual

        self.url_open(
            f"/my/invoices/{self.invoice.id}/pay",
            data={"csrf_token": self.csrf_token(), "method": "bank_transfer", "amount": str(owed + 1)},
            allow_redirects=False,
        )

        payment = self.env["account.payment"].search([("invoice_ids", "in", self.invoice.id)])
        self.assertEqual(payment.amount, owed)

    def test_another_customer_cannot_pay_the_invoice(self):
        self.authenticate(self.other.login, self.other.login)

        response = self.url_open(
            f"/my/invoices/{self.private_invoice.id}/pay",
            data={"csrf_token": self.csrf_token(), "method": "bank_transfer", "amount": "1"},
            allow_redirects=False,
        )

        self.assertIn(response.status_code, (301, 302, 303))
        self.assertTrue(response.headers["Location"].endswith("/my"))
        self.assertFalse(self.env["account.payment"].search([("invoice_ids", "in", self.private_invoice.id)]))

    def test_another_customer_cannot_open_the_receipt(self):
        payment = self.env["account.payment"].create_pending_payment(self.invoice, 1_000_000, "bank_transfer")
        payment.action_post()
        self.authenticate(self.other.login, self.other.login)

        response = self.url_open(f"/my/invoices/{self.invoice.id}/receipt/{payment.id}", allow_redirects=False)

        self.assertIn(response.status_code, (301, 302, 303))
        self.assertTrue(response.headers["Location"].endswith("/my"))

    def test_the_owner_opens_the_receipt_and_not_someone_elses(self):
        payment = self.env["account.payment"].create_pending_payment(self.invoice, 1_000_000, "cash")
        payment.action_post()
        self.authenticate(self.customer.login, self.customer.login)

        receipt = self.url_open(f"/my/invoices/{self.invoice.id}/receipt/{payment.id}")
        missing = self.url_open(f"/my/invoices/{self.invoice.id}/receipt/999999", allow_redirects=False)

        self.assertEqual(receipt.status_code, 200)
        self.assertIn("1000000", receipt.text.replace(",", "").replace("\xa0", "").replace(" ", ""))
        self.assertIn(missing.status_code, (301, 302, 303))
        self.assertTrue(missing.headers["Location"].endswith("/my"))
        self.assertEqual(self.entries(payment, "download").user_id, self.customer)

    def test_payos_checkout_follows_the_provider_and_a_paid_invoice_is_refused(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = False
        method.active = False
        self.authenticate(self.customer.login, self.customer.login)
        token = self.csrf_token()

        refused = self.url_open(
            f"/my/invoices/{self.invoice.id}/pay",
            data={"csrf_token": token, "method": "payos"},
            allow_redirects=False,
        )
        self.assertEqual(refused.status_code, 200)
        self.assertIn("PayOS is turned off", refused.text)
        self.assertFalse(
            self.env["payment.transaction"].search(
                [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
            )
        )

        provider.is_published = True
        method.active = True
        started = self.url_open(
            f"/my/invoices/{self.invoice.id}/pay",
            data={"csrf_token": token, "method": "payos"},
            allow_redirects=False,
        )
        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(len(transaction), 1)
        self.assertEqual(started.status_code, 200)
        self.assertIn('id="payos-pending"', started.text)
        self.assertFalse(transaction.payment_id)

        payment = self.env["account.payment"].create_pending_payment(
            self.private_invoice, self.private_invoice.amount_residual, "cash"
        )
        payment.action_post()
        paid = self.url_open(
            f"/my/invoices/{self.private_invoice.id}/pay",
            data={"csrf_token": token, "method": "bank_transfer"},
            allow_redirects=False,
        )
        self.assertTrue(paid.headers["Location"].endswith("/my"))

    def _pay(self, invoice, method):
        return self.url_open(
            f"/my/invoices/{invoice.id}/pay",
            data={"csrf_token": self.csrf_token(), "method": method},
            allow_redirects=False,
        )

    def test_the_invoice_page_submits_payment_for_that_invoice(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)

        page = self.url_open(f"/my/invoices/{self.invoice.id}")
        actions = re.findall(r'action="([^"]*)"', page.text)

        self.assertEqual(page.status_code, 200)
        self.assertNotIn("#{invoice.id}", page.text)
        self.assertIn(f"/my/invoices/{self.invoice.id}/pay", actions)
        self.assertIn('value="payos"', page.text)
        self.assertIn('value="bank_transfer"', page.text)

        paid = self.url_open(
            f"/my/invoices/{self.invoice.id}/pay",
            data={
                "csrf_token": self.csrf_token(),
                "method": "bank_transfer",
                "amount": str(self.invoice.amount_residual),
            },
            allow_redirects=False,
        )
        payment = self.env["account.payment"].search(
            [("invoice_ids", "in", self.invoice.id), ("method", "=", "bank_transfer")]
        )
        self.assertIn(paid.status_code, (301, 302, 303))
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.amount, self.invoice.amount_residual)

    def test_payos_waits_and_then_opens_the_same_link(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)

        waiting = self._pay(self.invoice, "payos")
        again = self._pay(self.invoice, "payos")
        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )

        self.assertEqual(waiting.status_code, 200)
        self.assertIn('id="payos-continue"', waiting.text)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

        transaction.with_context(payment_safe_write=True).write({"payos_checkout_url": "https://pay.example/checkout"})
        checkout = self._pay(self.invoice, "payos")
        self.assertEqual(checkout.status_code, 303)
        self.assertEqual(checkout.headers["Location"], "https://pay.example/checkout")
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

    def test_a_ready_payos_link_redirects_once_and_a_bad_url_does_not(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)
        client = PayosClient("id", "key", "checksum-key")
        client.request = lambda method, path, payload=None: (
            None if method == "GET" else {"data": {"checkoutUrl": "https://pay.example/created"}}
        )

        with (
            patch.dict(
                "os.environ",
                {"PAYOS_CLIENT_ID": "id", "PAYOS_API_KEY": "key", "PAYOS_CHECKSUM_KEY": "checksum-key"},
            ),
            patch("odoo.addons.sol_commerce.models.invoicing.scheduled_job.payos_client_from_env", return_value=client),
        ):
            opened = self._pay(self.invoice, "payos")
            repeated = self._pay(self.invoice, "payos")

        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(opened.headers["Location"], "https://pay.example/created")
        self.assertEqual(repeated.headers["Location"], "https://pay.example/created")
        self.assertEqual(len(transaction), 1)
        self.assertFalse(
            self.env["account.payment"].search([("invoice_ids", "in", self.invoice.id), ("method", "=", "online")])
        )

        transaction.with_context(payment_safe_write=True).write({"payos_checkout_url": "javascript:alert(1)"})
        refused = self._pay(self.invoice, "payos")
        self.assertEqual(refused.status_code, 200)
        self.assertIn('id="payos-unavailable"', refused.text)
        self.assertFalse(refused.headers.get("Location"))

    def test_a_payos_timeout_leaves_the_one_unpaid_transaction(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)
        client = PayosClient("id", "key", "checksum-key")

        def request(method, path, payload=None):
            raise requests.Timeout()

        client.request = request
        with (
            patch.dict(
                "os.environ",
                {"PAYOS_CLIENT_ID": "id", "PAYOS_API_KEY": "key", "PAYOS_CHECKSUM_KEY": "checksum-key"},
            ),
            patch("odoo.addons.sol_commerce.models.invoicing.scheduled_job.payos_client_from_env", return_value=client),
        ):
            waiting = self._pay(self.invoice, "payos")

        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(waiting.status_code, 200)
        self.assertIn('id="payos-pending"', waiting.text)
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

    def test_a_payos_link_for_the_wrong_amount_is_not_opened(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)
        client = PayosClient("id", "key", "checksum-key")
        client.request = lambda method, path, payload=None: {
            "data": {"amount": 1, "orderCode": 1, "checkoutUrl": "https://pay.example/wrong"}
        }

        with (
            patch.dict(
                "os.environ",
                {"PAYOS_CLIENT_ID": "id", "PAYOS_API_KEY": "key", "PAYOS_CHECKSUM_KEY": "checksum-key"},
            ),
            patch("odoo.addons.sol_commerce.models.invoicing.scheduled_job.payos_client_from_env", return_value=client),
        ):
            refused = self._pay(self.invoice, "payos")

        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(refused.status_code, 200)
        self.assertIn('id="payos-unavailable"', refused.text)
        self.assertFalse(refused.headers.get("Location"))
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

    def test_a_link_that_cannot_be_created_is_explained_and_the_next_click_starts_another(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)
        client = PayosClient("id", "key", "checksum-key")
        # Every code PayOS is asked about belongs to an order of another database.
        client.request = lambda method, path, payload=None: {
            "data": {"amount": 61_600, "orderCode": int(path.rsplit("/", 1)[-1]), "status": "PAID"}
        }
        environment = patch.dict(
            "os.environ",
            {"PAYOS_CLIENT_ID": "id", "PAYOS_API_KEY": "key", "PAYOS_CHECKSUM_KEY": "checksum-key"},
        )
        client_from_env = "odoo.addons.sol_commerce.models.invoicing.scheduled_job.payos_client_from_env"

        with environment, patch(client_from_env, return_value=client):
            refused = self._pay(self.invoice, "payos")

        stuck = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(refused.status_code, 200)
        self.assertIn('id="payos-unavailable"', refused.text)
        self.assertIn("The payment link could not be created. Go back to the payment and try again.", refused.text)
        self.assertNotIn("does not match", refused.text)
        self.assertEqual(stuck.mapped("state"), ["error"])

        client.request = lambda method, path, payload=None: (
            None if method == "GET" else {"data": {"checkoutUrl": "https://pay.example/second"}}
        )
        with environment, patch(client_from_env, return_value=client):
            opened = self._pay(self.invoice, "payos")

        transactions = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(opened.status_code, 303)
        self.assertEqual(opened.headers["Location"], "https://pay.example/second")
        self.assertEqual((transactions - stuck).state, "pending")
        self.assertEqual(stuck.state, "error")

    def test_a_finished_payos_job_without_a_link_stays_pending(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)

        waiting = self._pay(self.invoice, "payos")
        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        item = self.env["medilab.job.item"].search([("item_key", "=", transaction.reference)])
        item.status = "done"
        again = self._pay(self.invoice, "payos")

        self.assertEqual(waiting.status_code, 200)
        self.assertEqual(again.status_code, 200)
        self.assertIn('id="payos-pending"', again.text)
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

    def test_another_customer_cannot_start_payos(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.other.login, self.other.login)

        response = self._pay(self.invoice, "payos")

        self.assertIn(response.status_code, (301, 302, 303))
        self.assertTrue(response.headers["Location"].endswith("/my"))
        self.assertFalse(
            self.env["payment.transaction"].search(
                [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
            )
        )

    def test_the_portal_creates_a_link_when_payos_reports_the_order_missing(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)
        calls = []

        def request(method, url, json=None, headers=None, timeout=None):
            calls.append(method)
            if method == "GET":
                return self.payos_response(404, {"code": "404", "desc": "Not Found"})
            return self.payos_response(
                200,
                {
                    "code": "00",
                    "desc": "success",
                    "data": {
                        "status": "PENDING",
                        "paymentLinkId": "abc",
                        "checkoutUrl": "https://pay.payos.vn/web/abc",
                    },
                },
            )

        with (
            patch.dict(
                "os.environ",
                {"PAYOS_CLIENT_ID": "id", "PAYOS_API_KEY": "key", "PAYOS_CHECKSUM_KEY": "checksum-key"},
            ),
            patch("requests.request", side_effect=request),
        ):
            opened = self._pay(self.invoice, "payos")

        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(calls, ["GET", "POST"])
        self.assertEqual(opened.status_code, 303)
        self.assertEqual(opened.headers["Location"], "https://pay.payos.vn/web/abc")
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

    def test_the_portal_stops_when_payos_has_no_checkout_url(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)
        calls = []

        def request(method, url, json=None, headers=None, timeout=None):
            calls.append(method)
            order_code = int(url.rstrip("/").rsplit("/", 1)[-1])
            return self.payos_response(
                200,
                {
                    "code": "00",
                    "desc": "success",
                    "data": {
                        "id": "124c33293c934a85be5b7f8761a27a07",
                        "orderCode": order_code,
                        "amount": int(self.invoice.amount_residual),
                        "amountPaid": 0,
                        "amountRemaining": int(self.invoice.amount_residual),
                        "status": "PENDING",
                        "transactions": [],
                    },
                },
            )

        with (
            patch.dict(
                "os.environ",
                {"PAYOS_CLIENT_ID": "id", "PAYOS_API_KEY": "key", "PAYOS_CHECKSUM_KEY": "checksum-key"},
            ),
            patch("requests.request", side_effect=request),
        ):
            refused = self._pay(self.invoice, "payos")
            again = self._pay(self.invoice, "payos")

        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        self.assertEqual(calls, ["GET"])
        self.assertEqual(refused.status_code, 200)
        self.assertIn('id="payos-unavailable"', refused.text)
        self.assertIn("did not return a checkout URL", refused.text)
        self.assertEqual(again.status_code, 200)
        self.assertIn('id="payos-unavailable"', again.text)
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

    def test_a_running_payos_job_is_not_called_again(self):
        provider = self.env.ref("sol_commerce.payment_provider_payos")
        method = self.env.ref("sol_commerce.payment_method_payos_qr")
        provider.is_published = True
        method.active = True
        self.authenticate(self.customer.login, self.customer.login)
        waiting = self._pay(self.invoice, "payos")
        transaction = self.env["payment.transaction"].search(
            [("invoice_ids", "in", self.invoice.id), ("provider_code", "=", "payos")]
        )
        item = self.env["medilab.job.item"].search(
            [("item_key", "=", transaction.reference), ("job_id.key", "=", "payos.calls")]
        )
        item.status = "running"
        calls = []

        def request(method, url, json=None, headers=None, timeout=None):
            calls.append(method)
            return self.payos_response(500, {"code": "500", "desc": "error"})

        with (
            patch.dict(
                "os.environ",
                {"PAYOS_CLIENT_ID": "id", "PAYOS_API_KEY": "key", "PAYOS_CHECKSUM_KEY": "checksum-key"},
            ),
            patch("requests.request", side_effect=request),
        ):
            again = self._pay(self.invoice, "payos")

        self.assertEqual(waiting.status_code, 200)
        self.assertIn('id="payos-pending"', waiting.text)
        self.assertEqual(again.status_code, 200)
        self.assertIn('id="payos-pending"', again.text)
        self.assertFalse(calls)
        self.assertEqual(len(transaction), 1)
        self.assertFalse(transaction.payment_id)

    def payos_response(self, status, body):
        def raise_for_status():
            if status >= 400:
                raise requests.HTTPError(f"HTTP {status}")

        return type(
            "Response",
            (),
            {"status_code": status, "json": lambda self: body, "raise_for_status": lambda self: raise_for_status()},
        )()
