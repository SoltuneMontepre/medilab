from odoo.tests import TransactionCase, new_test_user, tagged

from .mobile_phones import push_token
from odoo.addons.sol_laboratory.constants.models import MODEL_MOBILE_DEVICE, MODEL_PUSH_DELIVERY


@tagged("post_install", "-at_install")
class TestPushTitles(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login="push_titles_user", groups="base.group_user")
        cls.device = push_token(cls.env, cls.user, "push-titles-token")

    def test_mobile_device_is_titled_by_its_phone(self):
        self.assertEqual(self.device.display_name, "Galaxy A55")

    def test_push_delivery_is_titled_by_its_phone(self):
        message = self.user.partner_id.message_post(body="Hello")
        delivery = self.env[MODEL_PUSH_DELIVERY].create({"message_id": message.id, "mobile_device_id": self.device.id})

        self.assertEqual(delivery.display_name, "Galaxy A55")

    def test_mobile_device_form_is_a_sheet(self):
        arch = self.env[MODEL_MOBILE_DEVICE].get_view(view_type="form")["arch"]

        self.assertIn("<sheet>", arch)
