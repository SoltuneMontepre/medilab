from urllib.parse import urlsplit

from odoo import http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.sol_commerce.constants.portal import ORDER_COUNTER
from odoo.addons.sol_commerce.services.customer_home import customer_home
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.constants.portal import DISPATCH_COUNTER
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env

SUPPORT_ENTRY = "sol_commerce.portal_entry_support"
# The Odoo icon of each card and setting of the portal home, by the page it opens, in the order the cards show.
ICONS = {
    "/orders": "format_list_bulleted",
    "/my/test-reports": "description",
    "/my/invoices": "receipt_long",
    "/support": "support",
    "/my/dispatches": "local_shipping",
    "/my/addresses": "location_on",
    "/my/security": "lock",
    "/my/notifications": "notifications",
    "/my/conversations": "forum",
    "/my/payment_method": "payments",
}
DEFAULT_ICON = "article"


class MedilabPortalHome(CustomerPortal):
    """The portal home lists the person's documents and settings, counted when the page is drawn."""

    @http.route(["/my", "/my/home"], type="http", auth="user", **FRONTEND_PAGE)
    def home(self, **kw):
        values = self._prepare_portal_layout_values()
        values.update(self._portal_home_sections(values["portal_entries"], values["portal_cards"]))
        if values["home_customer"]:
            values.update(customer_home(request_env(), values["home_documents"], values["home_alerts"]))
        return request.render("sol_commerce.portal_home", values)

    def _portal_home_sections(self, entries_by_category, cards):
        env = request_env()
        user = env.user
        customer = env[MODEL_CUSTOMER]._of_user(user)
        dispatches = env[MODEL_SUBCONTRACT_DISPATCH]
        subcontractor = bool(dispatches._portal_subcontractors(user))
        # A customer always sees their orders, and a subcontractor its dispatches, even before the first one.
        always = {ORDER_COUNTER} if customer else set()
        if subcontractor:
            always.add(DISPATCH_COUNTER)
        support = env.ref(SUPPORT_ENTRY, raise_if_not_found=False)
        # A setting with a counter, such as Conversations, shows as a document card.
        settings = cards.filtered(
            lambda entry: entry.is_config_card and entry != support and not entry.placeholder_count
        )
        documents = [self._portal_home_card(support)] if support and customer and support in cards else []
        for entry in (cards - settings - (support or cards.browse())).filtered("placeholder_count"):
            card = self._portal_home_document(entry, always)
            if card:
                documents.append(card)
        documents.sort(key=lambda card: self._portal_home_rank(card["entry"]))
        alerts = [
            self._portal_home_card(entry, count)
            for entry in entries_by_category.get("alert", [])
            if entry.placeholder_count and (count := self._portal_home_count(entry.placeholder_count))
        ]
        return {
            "home_customer": customer,
            "home_documents": documents,
            "home_settings": [self._portal_home_card(entry) for entry in settings._filter_visible_portal_cards()],
            "home_alerts": alerts,
        }

    def _portal_home_document(self, entry, always):
        """The card of a counted entry, or None when it has no document and need not show without one."""
        count = self._portal_home_count(entry.placeholder_count)
        if not count and entry.placeholder_count not in always:
            return None
        awaiting = None
        if entry.placeholder_count == DISPATCH_COUNTER:
            env = request_env()
            awaiting = env[MODEL_SUBCONTRACT_DISPATCH]._portal_awaiting_receipt_count(env.user)
        return self._portal_home_card(entry, count, awaiting)

    def _portal_home_card(self, entry, count=None, awaiting=None):
        return {
            "entry": entry,
            "icon": ICONS.get(urlsplit(entry.url or "").path, DEFAULT_ICON),
            "count": count,
            "awaiting": awaiting,
        }

    def _portal_home_rank(self, entry):
        path = urlsplit(entry.url or "").path
        return (list(ICONS).index(path) if path in ICONS else len(ICONS), entry.sequence, entry.id)

    def _portal_home_count(self, counter):
        # The same records as Odoo's home counters, counted in full.
        model_name, domain, access = self._prepare_portal_counter_values(counter)
        if not model_name or isinstance(domain, bool):
            return 0
        model = request_env()[model_name].sudo(request_env().su or access == "sudo")
        if access != "sudo" and isinstance(access, str) and not model.has_access(access):
            return 0
        return model.search_count(domain)
