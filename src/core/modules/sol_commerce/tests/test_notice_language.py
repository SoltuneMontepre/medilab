from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.orders import COLLECTION_PICKUP, STATUS_CLAIMED
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_RES_LANG
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

ENGLISH = "en_US"
VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestNoticeLanguage(OrderCase):
    """A customer reads what the system wrote for them in the language they read now, whatever language it was written
    in (SH-08)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env[MODEL_RES_LANG]._activate_lang(VIETNAMESE)
        cls.vietnam = cls.env.ref("base.vn")

    def notice(self, key):
        return self.env[MODEL_MAIL_MESSAGE].search([("notification_key", "=", key)])

    def test_an_order_notice_written_for_an_english_contact_reads_in_vietnamese(self):
        self.contact.lang = ENGLISH
        order = self.make_order([(self.lead_product, 1)], user_id=self.sales.id)

        order._notify_status(STATUS_CLAIMED)

        notice = self.notice(f"order:{order.id}:claimed").with_context(lang=VIETNAMESE)
        self.assertEqual(notice.reader_subject, "Đơn hàng đã được tiếp nhận")
        self.assertIn(
            f"Đơn hàng {order.name} đã được phòng thử nghiệm tiếp nhận.", assert_instance(notice.reader_body, str)
        )
        self.assertEqual(notice.with_context(lang=ENGLISH).reader_subject, "Order was claimed")

    def test_a_payment_notice_writes_the_amount_as_each_language_does(self):
        payment = self.env["account.payment"].new({"amount": 81000, "currency_id": self.env.ref("base.VND").id})

        text = payment._notice_text("receipt")

        vietnamese = text(self.env(context={"lang": VIETNAMESE}))
        english = text(self.env(context={"lang": ENGLISH}))
        self.assertIn("81.000", vietnamese)
        self.assertTrue(vietnamese.startswith("Đã ghi nhận khoản thanh toán"), vietnamese)
        self.assertIn("81,000", english)

    def test_the_pickup_address_names_the_country_in_the_language_of_the_page(self):
        self.customer.write({"street": "12 Nguyen Hue", "city": "Ho Chi Minh", "country_id": self.vietnam.id})
        order = self.make_order([(self.lead_product, 1)])

        order.with_context(lang=ENGLISH)._prefill_collection()

        self.assertEqual(order.collection_method, COLLECTION_PICKUP)
        self.assertIn("Việt Nam", assert_instance(order.with_context(lang=VIETNAMESE).collection_address, str))
        self.assertIn("Vietnam", assert_instance(order.with_context(lang=ENGLISH).collection_address, str))

    def test_an_address_sent_back_unchanged_keeps_its_other_languages(self):
        self.customer.write({"street": "12 Nguyen Hue", "city": "Ho Chi Minh", "country_id": self.vietnam.id})
        order = self.make_order([(self.lead_product, 1)])
        order._prefill_collection()
        shown = assert_instance(order.with_context(lang=VIETNAMESE).collection_address, str)

        order.with_context(lang=VIETNAMESE)._save_portal_collection({"collection_address": shown.replace("\n", "\r\n")})

        self.assertIn("Vietnam", assert_instance(order.with_context(lang=ENGLISH).collection_address, str))
