from werkzeug.exceptions import NotFound

from odoo import http
from odoo.fields import Domain
from odoo.http import request

from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_NOTIFICATION, MODEL_NOTIFICATION_PREFERENCE
from odoo.addons.sol_laboratory.constants.portal import NOTIFICATIONS_PAGE, SETTINGS_PAGE
from odoo.addons.sol_laboratory.constants.routes import FRONTEND_PAGE
from odoo.addons.sol_laboratory.services.request_env import request_env

NOTIFICATIONS_PER_PAGE = 20


class MedilabNotificationPortal(http.Controller):
    """The portal user's notices: the list of every notice, a notice's page, the bell's link to the document a notice
    is about, and marking them all read."""

    @http.route(
        [NOTIFICATIONS_PAGE, f"{NOTIFICATIONS_PAGE}/page/<int:page>"],
        type="http",
        auth="user",
        methods=["GET"],
        **FRONTEND_PAGE,
    )
    def portal_notifications(self, page=1, filterby="all", **kwargs):
        return request.render("sol_laboratory.portal_notifications", self._page_values(page, filterby))

    @http.route(SETTINGS_PAGE, type="http", auth="user", methods=["GET"], **FRONTEND_PAGE)
    def portal_settings(self, **kwargs):
        return request.render("sol_laboratory.portal_settings", self._settings_values())

    def _settings_values(self):
        return {
            "page_name": "settings",
            "subcontractor_rows": request_env()[MODEL_NOTIFICATION_PREFERENCE]._portal_subcontractor_rows(),
        }

    @http.route(
        f"{NOTIFICATIONS_PAGE}/<int:notification_id>", type="http", auth="user", methods=["GET"], **FRONTEND_PAGE
    )
    def portal_notification(self, notification_id, **kwargs):
        """Open one of the signed-in user's own notices; its first open is recorded and it is read."""
        notification = self._own_notification(notification_id)
        notification._portal_open()
        return request.render(
            "sol_laboratory.portal_notification",
            {
                "notification": notification,
                "message": notification.mail_message_id,
                "document_url": notification._portal_document_url(),
                "page_name": "notifications",
            },
        )

    @http.route(
        f"{NOTIFICATIONS_PAGE}/<int:notification_id>/open",
        type="http",
        auth="user",
        methods=["GET"],
        **FRONTEND_PAGE,
    )
    def portal_notification_document(self, notification_id, **kwargs):
        """Open the portal page of the document a notice is about, as the bell does, recording the notice opened and
        read; a notice whose document has no portal page opens the notice."""
        notification = self._own_notification(notification_id)
        notification._portal_open()
        return request.redirect(
            notification._portal_document_url() or f"{NOTIFICATIONS_PAGE}/{notification.id}", local=True
        )

    @http.route(f"{NOTIFICATIONS_PAGE}/read", type="http", auth="user", methods=["POST"], **FRONTEND_PAGE)
    def portal_notifications_read(self, redirect=None, **kwargs):
        """Mark every unread notice of the signed-in user read, then go back to the page the bell was opened on."""
        request_env()[MODEL_MAIL_NOTIFICATION]._portal_mark_all_read(request_env().user)
        return request.redirect(redirect or NOTIFICATIONS_PAGE, local=True)

    @http.route(f"{NOTIFICATIONS_PAGE}/subcontractor", type="http", auth="user", methods=["POST"], **FRONTEND_PAGE)
    def portal_save_subcontractor_notifications(self, **post):
        """Save where each of a subcontractor's events reaches the signed-in person; anyone else saves nothing."""
        preferences = request_env()[MODEL_NOTIFICATION_PREFERENCE]
        if not preferences._portal_subcontractor_rows():
            return request.redirect(NOTIFICATIONS_PAGE)
        preferences._portal_save_subcontractor_choices(set(post))
        return request.redirect(f"{SETTINGS_PAGE}?saved=1#subcontractor-preferences")

    def _own_notification(self, notification_id):
        """The signed-in user's own notice. A notice that is someone else's answers like one that does not exist."""
        model = request_env()[MODEL_MAIL_NOTIFICATION].sudo()
        notification = model.search(
            model._portal_domain(request_env().user) & Domain("id", "=", notification_id), limit=1
        )
        if not notification:
            raise NotFound()
        return notification

    def _page_values(self, page=1, filterby="all"):
        user = request_env().user
        notices = request_env()[MODEL_MAIL_NOTIFICATION].sudo()
        unread_domain = notices._portal_unread_domain(user)
        unread_count = notices.search_count(unread_domain)
        filterby = "unread" if filterby == "unread" else "all"
        domain = unread_domain if filterby == "unread" else notices._portal_domain(user)
        pager = portal_pager(
            url=NOTIFICATIONS_PAGE,
            total=notices.search_count(domain),
            page=page,
            step=NOTIFICATIONS_PER_PAGE,
            url_args={"filterby": filterby},
        )
        return {
            "notifications": notices.search(
                domain, order="id desc", limit=NOTIFICATIONS_PER_PAGE, offset=pager["offset"]
            ),
            "pager": pager,
            "page_name": "notifications",
            "filterby": filterby,
            "unread_count": unread_count,
        }
