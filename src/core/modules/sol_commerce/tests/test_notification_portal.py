import re
from secrets import token_urlsafe

from odoo.tests import HttpCase, tagged

from odoo.addons.sol_commerce.constants.notifications import (
    EVENT_INVOICE_SENT,
    EVENT_ORDER_UPDATED,
    EVENT_QUOTATION_SENT,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACTOR
from odoo.addons.sol_laboratory.constants.notifications import CHANNEL_EMAIL


@tagged("post_install", "-at_install")
class TestNotificationPortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.business = cls.env["res.partner"].create({"name": "An Phu", "is_company": True, "vat": "0312345678"})
        cls.hoa = cls.env["res.partner"].create(
            {"name": "Hoa", "email": "hoa@example.com", "parent_id": cls.business.id, "type": "contact"}
        )
        cls.khoa = cls.env["res.partner"].create(
            {"name": "Khoa", "email": "khoa@example.com", "parent_id": cls.business.id, "type": "contact"}
        )
        cls.user = cls.env["res.users"].create(
            {
                "name": "Hoa",
                "login": "hoa.portal",
                "password": "hoa.portal",
                "partner_id": cls.hoa.id,
                "group_ids": [(6, 0, cls.env.ref("base.group_portal").ids)],
            }
        )
        subtype = cls.env["mail.message.subtype"]
        cls.quotation_sent = subtype._event(EVENT_QUOTATION_SENT)
        cls.order_updated = subtype._event(EVENT_ORDER_UPDATED)
        cls.invoice_sent = subtype._event(EVENT_INVOICE_SENT)

    def save(self, **fields):
        self.authenticate("hoa.portal", "hoa.portal")
        page = self.url_open("/my/settings")
        found = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        self.assertIsNotNone(found)
        token = found.group(1) if found else ""
        return self.url_open("/my/settings", data={"csrf_token": token, **fields})

    def test_settings_lists_preferences_and_the_notification_list_links_to_them(self):
        self.authenticate("hoa.portal", "hoa.portal")
        page = self.url_open("/my/settings")
        self.assertEqual(page.status_code, 200)
        self.assertIn("event-quotation.sent", page.text)
        self.assertIn("event-invoice.sent", page.text)
        notices = self.url_open("/my/notifications")
        self.assertNotIn('id="notification-preferences"', notices.text)
        self.assertIn("/my/settings#notification-preferences", notices.text)

    def test_saving_turns_a_channel_off_for_the_next_notification(self):
        response = self.save(**{"order.updated:popup": "on"})
        self.assertTrue(response.url.endswith("saved=1#notification-preferences"))
        channels = self.env["mail.message"]._channels_for(self.hoa, self.order_updated)
        self.assertNotIn(CHANNEL_EMAIL, channels)

    def test_saving_never_switches_a_mandatory_event_off(self):
        self.save()
        channels = self.env["mail.message"]._channels_for(self.hoa, self.invoice_sent)
        self.assertIn(CHANNEL_EMAIL, channels)
        preferences = self.env["medilab.notification.preference"].search(
            [("user_id", "=", self.user.id), ("event_id", "=", self.invoice_sent.id)]
        )
        self.assertFalse(preferences)

    def test_saving_a_contact_routes_the_event_to_it(self):
        self.save(**{"contact:quotation.sent": str(self.khoa.id), "quotation.sent:email": "on"})
        recipients = self.env["mail.message"]._event_partners(self.quotation_sent, self.hoa)
        self.assertEqual(recipients, self.khoa)

    def test_a_form_post_is_not_answered_by_the_page_route(self):
        self.authenticate("hoa.portal", "hoa.portal")
        response = self.url_open("/my/notifications", data={"csrf_token": "wrong"})
        self.assertNotEqual(response.status_code, 200)

    def test_a_subcontractors_person_reads_their_notices_without_the_customer_preferences(self):
        subcontractor = self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"})
        contact = self.env["res.partner"].create({"name": "Nguyen Thi Lan", "parent_id": subcontractor.partner_id.id})
        user = self.env["res.users"].create(
            {
                "login": "lan.northern",
                "partner_id": contact.id,
                "group_ids": [(6, 0, self.env.ref("base.group_portal").ids)],
            }
        )
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

        page = self.url_open("/my/notifications")
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        saved = self.url_open(
            "/my/notifications", data={"csrf_token": token.group(1) if token else "", "order.updated:email": "on"}
        )

        self.assertEqual(page.status_code, 200)
        self.assertIn("No notifications yet.", page.text)
        self.assertNotIn('id="notification-preferences"', page.text)
        self.assertNotIn("saved=1", saved.url)
        self.assertFalse(self.env["medilab.notification.preference"].search([("user_id", "=", user.id)]))

    def test_a_subcontractors_person_is_sent_from_the_customers_pages_to_their_portal_home(self):
        subcontractor = self.env[MODEL_SUBCONTRACTOR].create({"name": "Southern Testing Laboratory"})
        contact = self.env["res.partner"].create({"name": "Tran Van Binh", "parent_id": subcontractor.partner_id.id})
        user = self.env["res.users"].create(
            {
                "login": "binh.southern",
                "partner_id": contact.id,
                "group_ids": [(6, 0, self.env.ref("base.group_portal").ids)],
            }
        )
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

        for page in ("/catalog", "/cart", "/orders", "/support", "/support/new"):
            self.assertTrue(self.url_open(page).url.endswith("/my"), page)

        self.authenticate(None, None)
        self.assertTrue(self.url_open("/catalog").url.endswith("/catalog"))
