from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_PERMISSION, MODEL_ROLE, MODEL_TEST_REPORT_DELIVERY_START
from odoo.addons.sol_laboratory.tests.report_case import ReportCase

# Each salesperson reads every order and edits their own.
SALES_PERMISSIONS = ("order.read.all", "order.edit.own")


class SalesDeliveryCase(ReportCase):
    """The lead request comes from an order of 1,000,000 VND that Phan Thi Thu sells, paid in full. Do Van Nam is
    another salesperson; neither reads test reports."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sales_role = cls.env[MODEL_ROLE].create({"name": "Sales", "code": "qa_sales"})
        cls.env.ref("sol_laboratory.task_type_report_delivery").role_id = cls.sales_role
        cls.salesperson = cls.create_person("Phan Thi Thu", login="thu.phan", roles=cls.sales_role)
        cls.other_salesperson = cls.create_person("Do Van Nam", login="nam.do", roles=cls.sales_role)
        permissions = cls.env[MODEL_PERMISSION].search([("code", "in", SALES_PERMISSIONS)])
        (cls.salesperson | cls.other_salesperson).permission_ids = permissions
        cls.contact = cls.env["res.partner"].create(
            {"name": "Bui Thi Mai", "parent_id": cls.customer.partner_id.id, "email": "mai@anphu.example"}
        )
        product = cls.env["product.product"].create(
            {"name": "Lead test", "type": "service", "invoice_policy": "order", "list_price": 1_000_000}
        )
        cls.order = cls.env[MODEL_SALE_ORDER].create(
            {
                "partner_id": cls.contact.id,
                "customer_id": cls.customer.partner_id.id,
                "source": "sales",
                "state": "sale",
                "order_status": "confirmed",
                "on_credit": True,
                "user_id": cls.salesperson.user_id.id,
                "test_request_id": cls.request.id,
                "order_line": [(0, 0, {"product_id": product.id, "price_unit": 1_000_000, "tax_ids": False})],
            }
        )

    def issue(self):
        self.complete()
        self.sign()
        return self.report()

    def start_from_order(self, method, person=None, **values):
        """Open Start report delivery on the order as the person and start it with the values given."""
        order = self.as_person(self.order, person or self.salesperson)
        action = order.action_start_report_delivery()
        wizard = (
            self.env[MODEL_TEST_REPORT_DELIVERY_START]
            .with_user(order.env.user)
            .with_context(**action["context"])
            .create({"delivery_method": method, **values})
        )
        return wizard.action_start()
