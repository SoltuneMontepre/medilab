import re

from odoo.tests import tagged

from .portal_case import PortalCase
from odoo.addons.sol_commerce.constants.notifications import EVENT_ORDER_UPDATED
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_MAIL_MESSAGE_SUBTYPE
from odoo.addons.sol_laboratory.constants.notifications import CHANNEL_EMAIL, CHANNEL_POPUP

COUNT = re.compile(r'o_medilab_notification_count"[^>]*>([^<]+)<')


@tagged("post_install", "-at_install")
class TestPortalBellOrders(PortalCase):
    """A customer's bell sits in the portal header, receives every event by default and opens the order a notice is
    about."""

    def setUp(self):
        super().setUp()
        self.event = self.env[MODEL_MAIL_MESSAGE_SUBTYPE]._event(EVENT_ORDER_UPDATED)
        self.order = self.make_order([(self.lead_product, 1)], status="submitted")

    def notice(self, key="order"):
        message = self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_ORDER_UPDATED,
            self.order,
            f"bell-order-{key}",
            "Your order is being tested.",
            subject=self.order.name,
            partners=self.contact,
        )
        return message.notification_ids.filtered(lambda item: item.res_partner_id == self.contact)

    def count(self, path="/orders"):
        found = COUNT.search(self.page(path))
        return found.group(1) if found else None

    def test_a_customer_gets_an_event_by_email_and_in_the_portal_without_choosing(self):
        channels = self.env[MODEL_MAIL_MESSAGE]._channels_for(self.contact, self.event)
        notice = self.notice()

        self.assertEqual(channels, {CHANNEL_EMAIL, CHANNEL_POPUP})
        self.assertTrue(notice.portal_visible)
        self.assertTrue(notice.mail_mail_id)
        portal = re.search(
            rf'<input[^>]*name="{re.escape(EVENT_ORDER_UPDATED)}:popup"[^>]*>', self.page("/my/settings")
        )
        self.assertTrue(portal and "checked" in portal.group(0))

    def test_choosing_an_order_notice_opens_the_order_and_lowers_the_count(self):
        notice = self.notice()
        self.assertEqual(self.count(), "1")

        response = self.url_open(f"/my/notifications/{notice.id}/open")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.url.endswith(f"/orders/{self.order.id}"))
        self.assertIsNone(COUNT.search(response.text))

    def test_the_notice_page_offers_its_order(self):
        notice = self.notice()

        page = self.tree(f"/my/notifications/{notice.id}")

        self.assertEqual(self.texts(page, "//a[@id='notification-document']/@href"), [f"/orders/{self.order.id}"])

    def test_the_bell_sits_between_the_language_menu_and_the_user_menu(self):
        page = self.page("/orders")

        language = page.index("o_medilab_language_switcher")
        bell = page.index("o_medilab_notification_bell")
        user_menu = page.index("js_usermenu")
        self.assertLess(language, bell)
        self.assertLess(bell, user_menu)

    def test_a_notice_titled_with_its_order_shows_its_event_and_the_order_number(self):
        notice = self.notice()

        page = self.tree("/orders")

        item = f"//a[@id='bell-notification-{notice.id}']"
        subject = "".join(self.texts(page, f"{item}//span[contains(@class, 'o_medilab_notification_subject')]//text()"))
        self.assertIn(self.event.name, subject)
        self.assertEqual(
            self.texts(page, f"{item}//span[@class='o_medilab_notification_reference']/text()"), [self.order.name]
        )

    def test_the_list_of_notices_links_to_preferences_in_settings(self):
        self.notice()

        page = self.page("/my/notifications")

        self.assertIn('id="portal-notifications"', page)
        self.assertNotIn('id="notification-preferences"', page)
        self.assertIn('/my/settings#notification-preferences', page)
        self.assertIn('id="notification-preferences"', self.page("/my/settings"))
