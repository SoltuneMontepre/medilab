from unittest.mock import patch

import requests

from odoo.tests import tagged

from .invoicing_case import InvoicingCase, post_legacy_advance_invoice
from odoo.addons.sol_commerce.constants.xml_ids import PAYOS_ORDER_SEQUENCE
from odoo.addons.sol_commerce.models.invoicing.payment_transaction_order_code import DATABASE_CREATED_PARAMETER
from odoo.addons.sol_commerce.models.invoicing.scheduled_job import (
    PAYOS_DESCRIPTION_LIMIT,
    PAYOS_LINK_EXISTS,
    PAYOS_LINK_MISMATCH,
    PAYOS_ORDER_CODE_TRIES,
)
from odoo.addons.sol_commerce.services.payos_client import PayosClient
from odoo.addons.sol_laboratory.tests.audit_case import AuditLookup

CLIENT_FROM_ENV = "odoo.addons.sol_commerce.models.invoicing.scheduled_job.payos_client_from_env"


@tagged("post_install", "-at_install")
class TestPayosOrderCodes(AuditLookup, InvoicingCase):
    """A PayOS channel keeps the order codes of a database that is gone, so a database never reuses them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("sol_commerce.payment_provider_payos").is_published = True
        cls.env.ref("sol_commerce.payment_method_payos_qr").active = True
        cls.invoice = post_legacy_advance_invoice(cls.order)
        cls.transactions = cls.env["payment.transaction"]
        cls.sequence = cls.env.ref(PAYOS_ORDER_SEQUENCE)

    def created_at(self, moment):
        self.env["ir.config_parameter"].set_str(DATABASE_CREATED_PARAMETER, moment)

    def next_number(self):
        """The next number of the sequence, read again from the database."""
        self.sequence.invalidate_recordset(["number_next_actual"])
        return self.sequence.number_next_actual

    def transaction(self):
        return self.transactions._create_payos_transaction(self.invoice)

    def calls_item(self, transaction):
        return self.env["medilab.job.item"].search(
            [("item_key", "=", transaction.reference), ("job_id.key", "=", "payos.calls")]
        )

    def run_calls(self, item, request):
        """Run the item as the portal and the cron do, with PayOS answered by ``request``."""
        client = PayosClient("id", "key", "checksum-key")
        client.request = request
        self.assertTrue(item.job_id._claim_pending_item(item))
        with patch(CLIENT_FROM_ENV, return_value=client):
            item.job_id._run_claimed_item(item)

    def other_order(self, order_code):
        """What PayOS answers for a code an earlier database used: its own order, for another amount."""
        return {"data": {"orderCode": order_code, "amount": 61_600, "status": "PAID"}}

    def test_a_database_starts_at_the_seconds_from_2026_to_its_creation(self):
        self.created_at("2026-12-08 09:00:00")
        first = self.transactions._payos_first_order_code()
        self.assertEqual(first, 29_494_800)

        self.created_at("2026-12-08 09:00:05")
        self.assertEqual(self.transactions._payos_first_order_code(), first + 5)

        # A database created thirty years later still starts within the bank memo.
        self.created_at("2056-12-08 09:00:00")
        self.assertLessEqual(len(str(self.transactions._payos_first_order_code())), PAYOS_DESCRIPTION_LIMIT)

    def test_installing_started_the_sequence_at_the_creation_of_this_database(self):
        self.assertGreaterEqual(self.next_number(), self.transactions._payos_first_order_code())

    def test_the_sequence_is_raised_to_the_first_code_and_never_lowered(self):
        self.created_at("2026-12-08 09:00:00")
        self.sequence.write({"number_next": 100_003})

        self.transactions._payos_start_order_codes()
        transaction = self.transaction()

        self.assertEqual(transaction.reference, "29494800")
        self.assertEqual(transaction.provider_reference, "29494800")
        self.assertEqual(self.next_number(), 29_494_801)

        self.created_at("2026-06-01 00:00:00")
        self.transactions._payos_start_order_codes()

        self.assertEqual(self.next_number(), 29_494_801)

    def test_a_taken_order_code_moves_the_payment_to_the_next_code(self):
        transaction = self.transaction()
        item = self.calls_item(transaction)
        taken = transaction.reference
        posted = []

        def request(method, path, payload=None):
            if method == "POST":
                posted.append(payload)
                return {"data": {"checkoutUrl": "https://pay.example/free", **(payload or {})}}
            order_code = int(path.rsplit("/", 1)[-1])
            return self.other_order(order_code) if str(order_code) == taken else None

        self.run_calls(item, request)

        code = transaction.reference
        self.assertGreater(int(code), int(taken))
        self.assertEqual(transaction.provider_reference, code)
        self.assertEqual(transaction.payos_checkout_url, "https://pay.example/free")
        self.assertEqual(transaction.state, "pending")
        self.assertEqual([(payload["orderCode"], payload["description"]) for payload in posted], [(int(code), code)])
        self.assertEqual((item.status, item.item_key), ("done", code))
        self.assertEqual(self.calls_item(transaction), item)
        jobs = self.env["medilab.job.item"].search(
            [("document_id", "=", transaction.id), ("job_id.key", "=", "payos.poll")]
        )
        self.assertEqual(jobs.mapped("item_key"), [code])
        self.assertIn(
            f"PayOS holds the order code {taken} for another order, so the payment link uses {code}",
            self.entries(transaction, "integration").mapped("note"),
        )

        # Nothing is found by the code of the other order, and the transfer of the new code is recorded.
        self.assertFalse(self.transactions._payos_link(taken))
        transfer = {"code": "00", "amount": int(transaction.amount), "reference": "FT-FREE-1"}
        self.assertFalse(self.transactions._payos_apply_webhook({**transfer, "orderCode": int(taken)}))
        self.assertEqual(self.transactions._payos_apply_webhook({**transfer, "orderCode": int(code)}), transaction)
        self.assertEqual(transaction.state, "done")
        self.assertEqual(transaction.payos_bank_reference, "FT-FREE-1")

    def test_a_payment_tries_a_bounded_number_of_codes_then_gives_the_draft_up(self):
        transaction = self.transaction()
        item = self.calls_item(transaction)
        calls = []

        def request(method, path, payload=None):
            calls.append(method)
            return self.other_order(int(path.rsplit("/", 1)[-1]))

        self.run_calls(item, request)

        self.assertEqual(calls, ["GET"] * PAYOS_ORDER_CODE_TRIES)
        self.assertEqual((item.status, item.last_error), ("failed", PAYOS_LINK_MISMATCH))
        self.assertEqual((transaction.state, transaction.payos_link_closed), ("error", True))
        self.assertEqual(transaction.state_message, f"PayOS could not create the payment link {transaction.reference}")
        self.assertFalse(transaction.payos_checkout_url)

        # A transfer of the other order under that code is not recorded on the payment that gave up.
        paid = {"code": "00", "orderCode": int(transaction.reference), "amount": 61_600, "reference": "FT-OTHER-1"}
        self.assertFalse(self.transactions._payos_apply_webhook(paid))
        self.assertFalse(self.transactions._payos_link(transaction.reference))
        self.assertEqual(transaction.state, "error")
        self.assertFalse(transaction.payos_bank_reference)

        # The next click starts another link, on a code above the ones tried.
        again = self.transactions.portal_start_payos(self.invoice)
        self.assertNotEqual(again, transaction)
        self.assertEqual(again.state, "draft")
        self.assertGreater(int(again.reference), int(transaction.reference) + PAYOS_ORDER_CODE_TRIES - 1)

    def test_a_link_that_failed_its_last_attempt_is_given_up(self):
        transaction = self.transaction()
        item = self.calls_item(transaction)
        item.attempts = item.job_id.max_attempts - 1

        def request(method, path, payload=None):
            raise requests.Timeout

        self.run_calls(item, request)

        self.assertEqual(item.status, "failed")
        self.assertEqual(transaction.state, "error")
        self.assertNotEqual(self.transactions.portal_start_payos(self.invoice), transaction)

    def test_a_timeout_before_the_last_attempt_keeps_the_draft(self):
        transaction = self.transaction()
        item = self.calls_item(transaction)

        def request(method, path, payload=None):
            raise requests.Timeout

        self.run_calls(item, request)

        self.assertEqual(item.status, "pending")
        self.assertEqual(transaction.state, "draft")
        self.assertEqual(self.transactions.portal_start_payos(self.invoice), transaction)

    def test_an_order_payos_already_has_keeps_its_draft_for_the_poll(self):
        transaction = self.transaction()
        item = self.calls_item(transaction)

        def request(method, path, payload=None):
            return {"data": {"orderCode": int(transaction.reference), "amount": int(transaction.amount)}}

        self.run_calls(item, request)

        self.assertEqual((item.status, item.last_error), ("failed", PAYOS_LINK_EXISTS))
        self.assertEqual(transaction.state, "draft")
        self.assertEqual(self.transactions.portal_start_payos(self.invoice), transaction)

    def test_a_transaction_in_error_gets_no_link_when_its_item_is_retried(self):
        transaction = self.transaction()
        item = self.calls_item(transaction)
        self.run_calls(item, lambda method, path, payload=None: self.other_order(int(path.rsplit("/", 1)[-1])))
        calls = []
        item.action_retry()

        self.run_calls(item, lambda method, path, payload=None: calls.append(method))

        self.assertFalse(calls)
        self.assertEqual(item.status, "done")
        self.assertEqual(transaction.state, "error")
        self.assertFalse(transaction.payos_checkout_url)
