from odoo import http
from odoo.http import request

from odoo.addons.sol_commerce.constants.models import MODEL_NOTIFICATION_CONTACT
from odoo.addons.sol_commerce.constants.notifications import (
    EVENT_INVOICE_OVERDUE,
    EVENT_INVOICE_SENT,
    EVENT_ORDER_UPDATED,
    EVENT_PAYMENT_RECEIPT,
    EVENT_PAYMENT_REJECTED,
    EVENT_QUOTATION_SENT,
    EVENT_RESULT_RELEASED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CUSTOMER,
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_NOTIFICATION_PREFERENCE,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.constants.notifications import CHANNEL_EMAIL, CHANNEL_POPUP, EVENT_TEST_REPORT_PICKUP
from odoo.addons.sol_laboratory.constants.portal import NOTIFICATIONS_PAGE, SETTINGS_PAGE
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.controllers.portal_notifications import MedilabNotificationPortal
from odoo.addons.sol_laboratory.services.request_env import request_env

# The event types a customer chooses for, in the order the page lists them.
CUSTOMER_EVENTS = (
    EVENT_ORDER_UPDATED,
    EVENT_QUOTATION_SENT,
    EVENT_INVOICE_SENT,
    EVENT_INVOICE_OVERDUE,
    EVENT_PAYMENT_RECEIPT,
    EVENT_PAYMENT_REJECTED,
    EVENT_RESULT_RELEASED,
    EVENT_TEST_REPORT_PICKUP,
)


class NotificationPortal(MedilabNotificationPortal):
    """The customer's notification preferences in account settings."""

    @http.route([SETTINGS_PAGE, NOTIFICATIONS_PAGE], type="http", auth="user", methods=["POST"], **FRONTEND_PAGE)
    def portal_save_notifications(self, **post):
        if not self._chooses_events():
            return request.redirect(NOTIFICATIONS_PAGE)
        preferences = request_env()[MODEL_NOTIFICATION_PREFERENCE]
        routes = request_env()[MODEL_NOTIFICATION_CONTACT]
        business = self._business()
        contacts = self._contacts(business)
        for event in self._events():
            if not event.mandatory:
                for channel in (CHANNEL_EMAIL, CHANNEL_POPUP):
                    preferences.set_own(event, channel, f"{event.code}:{channel}" in post)
            if business.is_company:
                chosen = contacts.filtered(
                    lambda contact, code=event.code: str(contact.id) == post.get(f"contact:{code}")
                )
                routes.set_own(event, chosen[:1])
        return request.redirect(f"{SETTINGS_PAGE}?saved=1#notification-preferences")

    def _chooses_events(self):
        """False for a subcontractor's person who is no customer's: none of the events is about them."""
        env = request_env()
        user = env.user
        return bool(env[MODEL_CUSTOMER]._of_user(user)) or not env[MODEL_SUBCONTRACT_DISPATCH]._portal_subcontractors(
            user
        )

    def _business(self):
        return request_env().user.partner_id.commercial_partner_id

    def _contacts(self, business):
        return business.child_ids if business.is_company else business.browse()

    def _events(self):
        events = request_env()[MODEL_MAIL_MESSAGE_SUBTYPE].sudo().search([("code", "in", CUSTOMER_EVENTS)])
        return events.sorted(key=lambda event: CUSTOMER_EVENTS.index(event.code))

    def _settings_values(self):
        values = super()._settings_values()
        values["rows"] = []
        if not self._chooses_events():
            return values
        user = request_env().user
        messages = request_env()[MODEL_MAIL_MESSAGE].sudo()
        business = self._business()
        routes = request_env()[MODEL_NOTIFICATION_CONTACT].sudo().search([("partner_id", "=", business.id)])
        rows = []
        for event in self._events():
            popup, email, _push = messages._preferred_channels(user, event)
            rows.append(
                {
                    "event": event,
                    "mandatory": event.mandatory,
                    "email": email or event.mandatory,
                    "popup": popup or event.mandatory,
                    "contact_id": routes.filtered(lambda route, event=event: route.event_id == event).contact_id.id,
                }
            )
        values.update(rows=rows, is_business=business.is_company, contacts=self._contacts(business))
        return values
