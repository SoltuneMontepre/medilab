from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools.misc import formatLang

from .invoicing_case import InvoicingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_RES_LANG, MODEL_ROLE, MODEL_TASK
from odoo.addons.sol_laboratory.services.record_id import persisted_id

POSTING_TASK_TYPE = "sol_commerce.task_type_invoice_posting"
PAYMENT_TASK_TYPE = "sol_commerce.task_type_payment_review"


@tagged("post_install", "-at_install")
class TestInvoiceTasks(InvoicingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        role = cls.env[MODEL_ROLE].create({"code": "posting_accountant", "name": "Accountant"})
        cls.env.ref(POSTING_TASK_TYPE).role_id = role
        accountant = cls.env[MODEL_PERSON].create({"name": "Vo Thi Lan", "login": "posting.accountant"})
        accountant.role_ids = role
        cls.accountant = accountant.user_id
        cls.accountant.write({"group_ids": [Command.link(persisted_id(cls.env.ref("account.group_account_invoice")))]})
        cls.sales = cls.env[MODEL_PERSON].create({"name": "Nguyen Thi Thu", "login": "posting.sales"}).user_id

    def task_of(self, invoice):
        return self.env[MODEL_TASK].search([("document_model", "=", invoice._name), ("document_id", "in", invoice.ids)])

    def sales_draft(self):
        # Sales drafts an invoice with full rights, as the order's Create invoices dialog does.
        return self.order.with_user(self.sales).sudo().create_final_invoice()

    def test_an_invoice_sales_drafts_waits_for_the_accountant(self):
        draft = self.sales_draft()
        task = self.task_of(draft)

        self.assertEqual(task.type_id, self.env.ref(POSTING_TASK_TYPE))
        self.assertEqual(task.status, "open")
        self.assertTrue(task.deadline)
        self.assertIn(task, self.env[MODEL_TASK].with_user(self.accountant).search([("in_my_queue", "=", True)]))

        draft.with_user(self.accountant).action_post()

        self.assertEqual(task.status, "done")

    def test_an_invoice_the_accountant_drafts_has_no_task(self):
        draft = self.order.with_user(self.accountant).sudo().create_final_invoice()

        self.assertFalse(self.task_of(draft))

    def test_cancelling_the_invoice_cancels_its_task(self):
        draft = self.sales_draft()
        task = self.task_of(draft)

        draft.button_cancel()

        self.assertEqual(task.status, "cancelled")

    def test_a_transfer_sales_records_waits_for_the_accountant(self):
        invoice = self.sales_draft()
        invoice.action_post()
        payment = (
            self.env["account.payment"]
            .with_user(self.sales)
            .sudo()
            .create_pending_payment(invoice, invoice.amount_residual, "bank_transfer")
        )
        task = self.task_of(payment)

        self.assertEqual(task.type_id, self.env.ref("sol_commerce.task_type_payment_review"))
        self.assertEqual(task.status, "open")

        payment.rejection_reason = "No money arrived."
        payment.action_reject_payment()

        self.assertEqual(task.status, "cancelled")

    def test_the_payment_task_reads_in_each_language_with_the_amount_now(self):
        self.env[MODEL_RES_LANG]._activate_lang("vi_VN")
        self.env.ref(PAYMENT_TASK_TYPE).update_field_translations("name", {"vi_VN": "Xác nhận thanh toán"})
        invoice = self.sales_draft()
        invoice.action_post()
        payment = (
            self.env["account.payment"]
            .with_user(self.sales)
            .with_context(lang="vi_VN")
            .sudo()
            .create_pending_payment(invoice, invoice.amount_residual, "bank_transfer")
        )
        task = self.task_of(payment)

        payment.with_user(self.accountant).sudo().amount = invoice.amount_residual / 2

        reference = payment.memo or payment.partner_id.name
        for lang, type_name in (("en_US", "Payment confirmation"), ("vi_VN", "Xác nhận thanh toán")):
            amount = formatLang(self.env(context={"lang": lang}), payment.amount, currency_obj=payment.currency_id)
            self.assertEqual(task.with_context(lang=lang).name, f"{type_name}: {reference}, {amount}")
