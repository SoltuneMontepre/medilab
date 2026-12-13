from odoo.fields import Command, Domain
from odoo.tests import tagged
from odoo.tools import html2plaintext

from .order_case import OrderCase
from odoo.addons.mail.tools.discuss import Store
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_PERSON, MODEL_ROLE, MODEL_TASK
from odoo.addons.sol_laboratory.services.record_id import persisted_id

PAYMENT_TASK_TYPE = "sol_commerce.task_type_payment_review"
CONFIRMATION_TYPE = "sol_commerce.task_type_order_confirmation"


@tagged("post_install", "-at_install")
class TestPaymentConfirmationNotices(OrderCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        role = cls.env[MODEL_ROLE].create({"code": "notice_accountant", "name": "Accountant"})
        cls.env.ref(PAYMENT_TASK_TYPE).role_id = role
        cls.accountant_person = cls.env[MODEL_PERSON].create(
            {"name": "Le Thi Hanh", "login": "notice.accountant", "role_ids": role.ids}
        )
        cls.accountant = cls.accountant_person.user_id
        cls.accountant.write({"group_ids": [Command.link(persisted_id(cls.env.ref("account.group_account_invoice")))]})

    def transfer_sales_recorded(self):
        """A sent quotation whose full advance the customer paid by bank transfer, which Sales recorded."""
        order = self.sent_order()
        request = order.sudo().payment_request_id
        payment_id = (
            order.with_user(self.sales).sudo().action_record_collection(request.remaining_amount, "bank_transfer")
        )
        return order, self.env["account.payment"].browse(payment_id)

    def review_task(self, payment):
        return self.env[MODEL_TASK].search([("document_model", "=", payment._name), ("document_id", "=", payment.id)])

    def notified(self, partner, model, res_ids, code=None):
        domain = Domain(
            [
                ("res_partner_id", "=", partner.id),
                ("mail_message_id.model", "=", model),
                ("mail_message_id.res_id", "in", res_ids),
            ]
        )
        if code:
            domain &= Domain("mail_message_id.subtype_id.code", "=", code)
        return self.env["mail.notification"].search(domain)

    def test_creation_chatter_uses_the_readers_language(self):
        order, payment = self.transfer_sales_recorded()
        cases = (
            (order, "en_US", "vi_VN", "Sales Order created", "Đơn bán hàng được tạo"),
            (payment, "vi_VN", "en_US", "Thanh toán được tạo", "Payment created"),
        )
        for document, author_language, reader_language, stored, expected in cases:
            with self.subTest(model=document._name):
                note = document.with_context(lang=author_language)._message_log(
                    body=document.with_context(lang=author_language)._creation_message()
                )
                original = html2plaintext(note.body).strip()
                data = Store().add(note.with_context(lang=reader_language), "_store_message_fields").as_dict()
                displayed = data[MODEL_MAIL_MESSAGE][0]["body"][1]

                self.assertEqual(original, stored)
                self.assertEqual(html2plaintext(displayed).strip(), expected)
                self.assertEqual(html2plaintext(note.body).strip(), original)

    def test_a_recorded_transfer_tells_the_accountants_it_waits_in_their_queue(self):
        _order, payment = self.transfer_sales_recorded()

        task = self.review_task(payment)
        self.assertEqual(task.status, "open")
        self.assertTrue(self.notified(self.accountant.partner_id, MODEL_TASK, task.ids, "task.queued"))
        self.assertFalse(self.notified(self.sales.partner_id, MODEL_TASK, task.ids, "task.queued"))

    def test_confirming_without_claiming_moves_the_task_to_the_accountants_finished_tasks(self):
        _order, payment = self.transfer_sales_recorded()
        task = self.review_task(payment)

        payment.with_user(self.accountant).sudo().action_post()

        self.assertEqual((task.status, task.assignee_id), ("done", self.accountant_person))
        finished = (
            self.env[MODEL_TASK].with_user(self.accountant).search([("is_mine", "=", True), ("status", "=", "done")])
        )
        self.assertIn(task, finished)

    def test_a_confirmed_advance_tells_the_salesperson_and_leaves_the_order_to_confirm(self):
        order, payment = self.transfer_sales_recorded()

        payment.with_user(self.accountant).sudo().action_post()

        notices = order.message_ids.filtered(lambda message: "confirmed the payment" in (message.body or ""))
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices.partner_ids, self.sales.partner_id)
        invoices = order.sudo().invoice_ids
        self.assertTrue(invoices)
        self.assertFalse(
            self.notified(self.sales.partner_id, invoices._name, invoices.ids),
            "Sales is not told a draft invoice was assigned to them.",
        )
        confirmation = self.env[MODEL_TASK].search(
            [
                ("document_model", "=", order._name),
                ("document_id", "=", order.id),
                ("type_id", "=", self.env.ref(CONFIRMATION_TYPE).id),
            ]
        )
        self.assertEqual((confirmation.status, confirmation.assignee_id), ("assigned", self.sales_person))
