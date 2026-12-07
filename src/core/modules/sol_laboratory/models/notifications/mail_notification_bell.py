from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, MissingError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_DISCUSS_CHANNEL, MODEL_MAIL_NOTIFICATION, MODEL_RES_LANG

if TYPE_CHECKING:
    from medilab_model_types import Model_mail_notification as MailNotificationBellBase
else:
    MailNotificationBellBase = object

# How many of the newest notices the application's bell lists.
BELL_NOTICES = 8


# Thông Báo: the bell in the application's top bar, which lists a person's notices apart from their chats.
class MailNotificationBell(models.Model, MailNotificationBellBase):
    _inherit = MODEL_MAIL_NOTIFICATION

    @api.model
    def _bell_domain(self):
        """The signed-in user's notices in their inbox, without the messages of their chats."""
        return self._inbox_domain() & Domain("mail_message_id.model", "!=", MODEL_DISCUSS_CHANNEL)

    @api.model
    def get_bell_notices(self):
        """The signed-in user's newest notices as the bell lists them: event and title, document number, date and whether
        each is unread."""
        if self.env.user.share:
            return []
        notices = self.sudo().search(self._bell_domain(), order="id desc", limit=BELL_NOTICES)
        return [
            {
                "id": notice.id,
                **notice._bell_subject(),
                "reference": notice._portal_reference(),
                "date": fields.Datetime.to_string(notice.mail_message_id.date),
                "unread": not notice.is_read,
            }
            for notice in notices
        ]

    def _bell_subject(self):
        """The notice's event, then its own title when that does not already start with the event, as the portal bell
        shows them."""
        self.ensure_one()
        message = self.sudo().mail_message_id
        event = message.subtype_id.name or ""
        title = self._portal_title()
        if title.strip() in self._bell_document_names(message):
            title = ""
        if not title or (event and title.casefold().startswith(event.casefold())):
            return {"subject": title or event, "detail": ""}
        return {"subject": event or title, "detail": title if event else ""}

    @api.model
    def _bell_document_names(self, message):
        """The names of the message's document in every installed language, since a subject that only names its
        document is stored in the sender's language."""
        if not message.model or not message.res_id or message.model not in self.env:
            return set()
        document = self.env[message.model].sudo().browse(message.res_id).exists()
        if not document:
            return set()
        languages = [code for code, _name in self.env[MODEL_RES_LANG].get_installed()]
        return {document.with_context(lang=code).display_name for code in languages}

    def open_bell_notice(self):
        """Mark the notice read, as the inbox does, and open the document it is about."""
        self.ensure_one()
        if self.env.user.share:
            raise AccessError(self.env._("This notification belongs to someone else."))
        notice = self.sudo().search(self._bell_domain() & Domain("id", "=", self.id))
        if not notice:
            raise MissingError(self.env._("This notification is no longer in your inbox."))
        message = notice.mail_message_id
        message.with_user(self.env.user).set_message_done()
        if not message.model or not message.res_id or message.model not in self.env:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": message.model,
            "res_id": message.res_id,
            "views": [(False, "form")],
        }
