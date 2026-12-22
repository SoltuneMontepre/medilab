from odoo.tests import tagged

from .sales_delivery_case import SalesDeliveryCase
from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE, MODEL_TASK

FINAL_INVOICE_TYPE = "sol_commerce.task_type_final_invoice"


@tagged("post_install", "-at_install")
class TestFinalInvoiceTask(SalesDeliveryCase):
    """The order on credit waits in the accountants' queue for its final invoice once its testing is completed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        accountants = cls.env[MODEL_ROLE].create({"name": "Accountant", "code": "qa_accountant"})
        cls.env.ref(FINAL_INVOICE_TYPE).role_id = accountants
        cls.accountant = cls.create_person("Vo Thi Lan", login="lan.vo", roles=accountants)

    def invoice_task(self):
        return self.env[MODEL_TASK].search(
            [
                ("document_model", "=", MODEL_SALE_ORDER),
                ("document_id", "=", self.order.id),
                ("type_id", "=", self.env.ref(FINAL_INVOICE_TYPE).id),
            ]
        )

    def test_completed_testing_waits_for_the_accountant_until_the_invoice_is_drafted(self):
        self.complete()

        self.assertEqual(self.request.status, "completed")
        task = self.invoice_task()
        self.assertEqual(task.status, "open")
        self.assertTrue(task.deadline)
        queue = self.env[MODEL_TASK].with_user(self.accountant.user_id).search([("in_my_queue", "=", True)])
        self.assertIn(task, queue)
        self.order._create_final_invoice_task()
        self.assertEqual(len(self.invoice_task()), 1)

        self.order.create_final_invoice()

        self.assertEqual(task.status, "done")

    def test_resumed_testing_cancels_the_task_and_an_order_not_on_credit_gets_none(self):
        self.complete()
        task = self.invoice_task()

        self.request.sudo()._set_status("testing")

        self.assertEqual(task.status, "cancelled")
        self.order.on_credit = False
        self.order._create_final_invoice_task()
        self.assertEqual(self.invoice_task(), task)
