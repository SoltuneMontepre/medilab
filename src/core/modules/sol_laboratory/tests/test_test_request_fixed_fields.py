from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REQUEST_READER_GROUP


@tagged("post_install", "-at_install")
class TestTestRequestFixedFields(RequestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.editor = new_test_user(
            cls.env,
            login="request.fixed.editor",
            groups=f"base.group_user,{TEST_REQUEST_READER_GROUP},sol_laboratory.group_permission_test_request_edit_all",
        )
        cls.other_customer = cls.env[MODEL_CUSTOMER].create({"name": "Binh Minh Water JSC", "is_company": True})

    def test_the_code_never_changes_once_created(self):
        with self.assertRaises(UserError):
            self.request.with_user(self.editor).write({"code": "YC.CHANGED"})

        self.request.with_user(self.editor).write({"code": self.request.code})

    def test_a_draft_request_without_an_order_takes_another_customer_and_date(self):
        self.request.with_user(self.editor).write({"customer_id": self.other_customer.id, "request_date": "2026-10-01"})

        self.assertEqual(self.request.customer_id, self.other_customer)
        self.assertEqual(str(self.request.request_date), "2026-10-01")

    def test_a_confirmed_request_keeps_its_customer_and_date(self):
        self.request.action_confirm()
        request = self.request.with_user(self.editor)

        with self.assertRaises(UserError):
            request.write({"customer_id": self.other_customer.id})
        with self.assertRaises(UserError):
            request.write({"request_date": "2026-10-01"})
        request.write({"customer_id": self.customer.id, "report_language": "vi"})

    def test_a_request_from_an_order_keeps_its_customer(self):
        request = self.create_request()
        request.from_order = True

        with self.assertRaises(UserError):
            request.with_user(self.editor).write({"customer_id": self.other_customer.id})
