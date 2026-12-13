from odoo import fields
from odoo.tests import tagged
from odoo.tools import html2plaintext

from .order_case import OrderCase
from odoo.addons.mail.tools.discuss import Store
from odoo.addons.sol_commerce.constants.orders import COLLECTION_DROP_OFF, COLLECTION_PICKUP, STATUS_CLAIMED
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

    def shown(self, message, language):
        """The text of a message as the chatter shows it to a reader of the language."""
        data = Store().add(message.with_context(lang=language), "_store_message_fields").as_dict()
        return html2plaintext(data[MODEL_MAIL_MESSAGE][0]["body"][1])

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

    def test_the_chatter_shows_an_order_notice_in_the_readers_language(self):
        self.contact.lang = ENGLISH
        order = self.make_order([(self.lead_product, 1)], user_id=self.sales.id)

        order._notify_status(STATUS_CLAIMED)

        notice = self.notice(f"order:{order.id}:claimed")
        self.assertIn("was claimed by the laboratory", html2plaintext(notice.body))
        self.assertIn(f"Đơn hàng {order.name} đã được phòng thử nghiệm tiếp nhận.", self.shown(notice, VIETNAMESE))
        self.assertIn("was claimed by the laboratory", self.shown(notice, ENGLISH))

    def test_the_chatter_shows_changes_made_in_english_in_the_readers_language(self):
        order = self.make_order([(self.lead_product, 1)])
        order.write({"collection_method": COLLECTION_DROP_OFF, "expected_collection_date": False})
        self.env.cr.precommit.run()

        order.with_context(lang=ENGLISH).write(
            {"collection_method": COLLECTION_PICKUP, "expected_collection_date": fields.Date.today()}
        )
        self.env.cr.precommit.run()

        change = order.message_ids.filtered(lambda message: message.message_type == "tracking")[:1]
        self.assertIn("Collect Samples At", html2plaintext(change.body))
        shown = self.shown(change, VIETNAMESE)
        for text in ("Tại phòng thí nghiệm", "Tại địa chỉ khách hàng", "Lấy Mẫu Ở", "Không có", "Ngày Lấy Mẫu Dự Kiến"):
            self.assertIn(text, shown)
        self.assertNotIn("Collect Samples At", shown)
        self.assertIn("Collect Samples At", self.shown(change, ENGLISH))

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
