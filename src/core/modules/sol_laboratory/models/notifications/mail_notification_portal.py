import logging
from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CUSTOMER,
    MODEL_IR_CONFIG_PARAMETER,
    MODEL_MAIL_NOTIFICATION,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.constants.settings import NOTICE_PORTAL_SINCE_PARAMETER
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model

if TYPE_CHECKING:
    from medilab_model_types import Model_mail_notification as MailNotificationPortalBase
else:
    MailNotificationPortalBase = object

_logger = logging.getLogger(__name__)

# How many of the newest notices the portal bell lists.
BELL_NOTICES = 8


# Thông Báo: what the portal shows of a notice to its recipient, and the bell in the portal header.
class MailNotificationPortal(models.Model, MailNotificationPortalBase):
    _inherit = MODEL_MAIL_NOTIFICATION

    if not TYPE_CHECKING:
        # True when the recipient sees this notice in their portal, whatever happens to its email. It is kept apart from
        # notification_type, which Odoo reads as the channel.
        portal_visible = fields.Boolean(default=False, copy=False)
        # When the recipient first opened the notice in the portal; empty until then. It is kept apart from is_read,
        # which belongs to Odoo's inbox.
        portal_seen_at = fields.Datetime(readonly=True, copy=False)
        # When the recipient read the notice in the portal, by opening it or by marking all read from the bell; the bell
        # counts the notice while this is empty.
        portal_read_at = fields.Datetime(readonly=True, copy=False)

    @api.model
    def _portal_domain(self, user):
        """The notices the signed-in portal user may read: those addressed to the user's own contact, shown in the
        portal or, as before, delivered to the inbox. Another contact of the same business, or another customer, is
        never included.

        Code that does not know the portal columns, an older pod during a release or an older image after a rollback,
        leaves a mandatory notice unmarked. For a portal user it is shown from its event, when its message was written
        after the moment the columns were added. Mandatory emails sent before that stay out."""
        shown = Domain("portal_visible", "=", True) | Domain("notification_type", "=", "inbox")
        since = self._notice_portal_since() if user.share else None
        if since:
            shown |= Domain("mail_message_id.subtype_id.mandatory", "=", True) & Domain(
                "mail_message_id.create_date", ">=", since
            )
        return Domain("res_partner_id", "=", user.partner_id.id) & shown

    @api.model
    def _portal_unread_domain(self, user):
        """The portal user's notices the bell counts: neither opened nor marked read."""
        return self._portal_domain(user) & Domain("portal_seen_at", "=", False) & Domain("portal_read_at", "=", False)

    @api.model
    def _notice_portal_since(self):
        """When the portal columns were added, or None when it was not recorded or cannot be read."""
        value = self.env[MODEL_IR_CONFIG_PARAMETER].sudo().get_str(NOTICE_PORTAL_SINCE_PARAMETER)
        if not value:
            return None
        try:
            since = datetime.fromisoformat(value.strip())
        except ValueError:
            since = None
        if since is None or since.tzinfo:
            _logger.warning(
                "The value of %s is not a date in UTC; no mandatory notice is shown from it",
                NOTICE_PORTAL_SINCE_PARAMETER,
            )
            return None
        return since

    @api.model
    def _portal_bell(self, user):
        """The bell of a signed-in customer's or subcontractor's portal: how many of their notices are unread, and their
        newest notices. None for a visitor, the laboratory's people and other portal users, who have no bell."""
        if user._is_public() or not user.share:
            return None
        if not (
            self.env[MODEL_CUSTOMER]._of_user(user) or self.env[MODEL_SUBCONTRACT_DISPATCH]._portal_subcontractors(user)
        ):
            return None
        notices = self.sudo()
        return {
            "count": notices.search_count(self._portal_unread_domain(user)),
            "notices": notices.search(self._portal_domain(user), order="id desc", limit=BELL_NOTICES),
        }

    @api.model
    def _portal_mark_all_read(self, user):
        """Mark every unread notice of the portal user read, without recording it as opened."""
        self.sudo().search(self._portal_unread_domain(user)).write({"portal_read_at": fields.Datetime.now()})

    def _portal_unread(self):
        """True when the bell counts the notice."""
        self.ensure_one()
        return not self.portal_seen_at and not self.portal_read_at

    def _portal_title(self):
        """The notice's title in the reader's language: its subject, or its event when it has no subject of its own or
        its subject only names its document, which the reference shows."""
        self.ensure_one()
        message = self.mail_message_id
        subject = message.reader_subject or message.subject
        if subject and subject.strip() == self._portal_reference():
            subject = False
        return subject or message.subtype_id.name or ""

    def _portal_reference(self):
        """The number of the document the notice is about, such as the order's, shown beside its title."""
        self.ensure_one()
        return self.sudo().mail_message_id.record_name or ""

    def _portal_open(self):
        """Record that the recipient opened the notice: the first time is kept as when it was seen, and it is read.

        The condition is in the statement because two opens at once must not both write."""
        self.ensure_one()
        self.flush_recordset(["portal_seen_at", "portal_read_at"])
        now = fields.Datetime.now()
        self.env.cr.execute(
            SQL(
                "UPDATE %s SET portal_seen_at = COALESCE(portal_seen_at, %s), portal_read_at = COALESCE(portal_read_at, %s)"
                " WHERE id = %s AND (portal_seen_at IS NULL OR portal_read_at IS NULL)",
                SQL.identifier(self._table),
                now,
                now,
                self.id,
            )
        )
        self.invalidate_recordset(["portal_seen_at", "portal_read_at"])

    def _portal_document_url(self):
        """The portal page of the document the notice is about, or None when the document has none. A document names
        its page with ``_portal_notice_url``; one of Odoo's portal documents, such as an order or an invoice, has its own
        address."""
        self.ensure_one()
        message = self.sudo().mail_message_id
        if not message.model or not message.res_id or message.model not in self.env:
            return None
        document = dynamic_model(self.env, message.model).sudo().browse(message.res_id).exists()
        if not document:
            return None
        notice_url = getattr(document, "_portal_notice_url", None)
        if notice_url:
            path = notice_url()
        else:
            path = document["access_url"] if "access_url" in document._fields else None
        if isinstance(path, str) and path.startswith("/") and not path.startswith("//"):
            return path
        return None
