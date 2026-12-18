import json
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.fields import Command
from odoo.tools import mute_logger

from odoo.addons.mail.tools.discuss import Store
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_NOTIFICATION,
    MODEL_MAIL_PUSH,
    MODEL_MAIL_THREAD,
    MODEL_MOBILE_DEVICE,
    MODEL_NOTIFICATION_EVENT_RECIPIENT,
    MODEL_NOTIFICATION_PREFERENCE,
    MODEL_PERSON,
    MODEL_PUSH_DELIVERY,
    MODEL_SCHEDULED_JOB,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    CHANNEL_EMAIL,
    CHANNEL_POPUP,
    CHANNEL_PUSH,
    INBOX_BUS_NOTIFICATION,
    WEB_PUSH_CRON,
)
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_laboratory.services.notice_text import notice_html
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.services.staff_language import staff_env
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_mail_message as MailMessageBase
else:
    MailMessageBase = object

_logger = logging.getLogger(__name__)


def _apply_preference(preference, event, user, popup, email, push):
    if event.mandatory and not preference.enabled:
        return popup, email, push
    if preference.channel == CHANNEL_POPUP:
        return preference.enabled and bool(user), email, push
    if preference.channel == CHANNEL_EMAIL:
        return popup, preference.enabled, push
    if preference.channel == CHANNEL_PUSH:
        return popup, email, preference.enabled
    return popup, email, push


def _selected_channels(popup, email, push):
    channels = set()
    if popup:
        channels.add(CHANNEL_POPUP)
    if email:
        channels.add(CHANNEL_EMAIL)
    if push:
        channels.add(CHANNEL_PUSH)
    return channels


# Thông Báo
class MailMessage(models.Model, MailMessageBase):
    _inherit = MODEL_MAIL_MESSAGE

    if not TYPE_CHECKING:
        # Unique key that stops the same notification being created twice.
        notification_key = fields.Char(index=True, copy=False)
        # The subject of a notice the system writes, in every installed language; empty for a subject of codes only.
        reader_subject = fields.Char(string="Notice Title", translate=True, readonly=True, copy=False)
        # The text of a notice the system writes, in every installed language.
        reader_body = fields.Html(string="Notice Text", translate=True, readonly=True, copy=False)

    _notification_key_unique = models.UniqueIndex(
        "(notification_key) WHERE notification_key IS NOT NULL",
        "This notification already exists.",
    )

    @api.model
    def raise_event(self, code, document, key, body, subject=None, partners=None, attachments=None, reference=None):
        """Post one message for this key and queue each channel once.

        ``body`` is the text of the notice, or a function that writes it in the language and time zone of the
        environment it is given, so each email is written for its recipient and the portal shows each reader their own
        language. ``subject`` is a text or such a function too. ``reference`` names the document in the subject of the
        emails; without it, the document names itself.

        The provider is not called here. A second call, including from another transaction
        that loses the unique-key race, returns the message already stored.
        """
        event = self.env["mail.message.subtype"]._event(code)
        if not event:
            return self.browse()
        existing = self.sudo().search([("notification_key", "=", key)], limit=1)
        if existing:
            return existing
        recipients = self._event_partners(event, partners)
        notice = {"body": body, "reference": reference}
        reader = self._reader_env(recipients, partners)
        try:
            with self.env.cr.savepoint(), mute_logger("odoo.sql_db"):
                message = self.sudo().create(
                    {
                        "model": document._name,
                        "res_id": document.id,
                        "body": body(reader) if callable(body) else body,
                        "reader_body": self._in_every_language(body, reader, notice_html),
                        # Without a subject of its own, a notice is titled with its event in each reader's
                        # language.
                        "subject": (subject(reader) if callable(subject) else subject) or False,
                        "reader_subject": self._in_every_language(subject, reader),
                        "message_type": "notification",
                        "subtype_id": event.id,
                        "notification_key": key,
                        "attachment_ids": [Command.link(persisted_id(attachment)) for attachment in attachments]
                        if attachments
                        else [],
                    }
                )
                message._deliver(event, recipients, notice)
        except IntegrityError:
            return self.sudo().search([("notification_key", "=", key)], limit=1)
        return message

    @api.model
    def _reader_env(self, recipients, partners=None):
        """The environment the text kept on a notice is written in, which the application and the phones show: that of
        its customer when it has one, else of the person it concerns directly. The system writes it with full rights,
        as it writes the emails, so it reads the document in every language whoever raised the notice."""
        reader = recipients.filtered(self._is_customer)[:1] or (partners or recipients)[:1]
        env = self._recipient_env(reader) if reader else staff_env(self.env)
        return env(su=True)

    @api.model
    def _in_every_language(self, text, reader, shape: Callable[[object], str] = str):
        """A text the system writes, as a function of an environment, in every installed language and the reader's time
        zone; False for a text given as it is, such as a code or what a person typed."""
        if not callable(text):
            return False
        return in_every_language(self.env, lambda lang: shape(text(reader(context=dict(reader.context, lang=lang)))))

    def _keep_in_every_language(self, body, subject=None):
        """Keep again, in every language, the text and subject of notices written before the system kept them so, as
        functions of the environment that writes them."""
        for message in self.sudo():
            reader = message._reader_env(message.notification_ids.res_partner_id)
            values = {"reader_body": message._in_every_language(body, reader, notice_html)}
            if subject:
                values["reader_subject"] = message._in_every_language(subject, reader)
            message.write(values)

    def _store_extra_fields(self, res, *, format_reply):
        """The chatter and the inbox show the text and subject the system kept in every language in their reader's
        language, whoever's language they were written in."""
        super()._store_extra_fields(res, format_reply=format_reply)
        language = self.env.lang if res.is_for_current_user() else res.target_user().lang or self.env.lang
        res.attr(
            "body",
            value=lambda message: message.sudo().with_context(lang=language).reader_body,
            predicate=lambda message: bool(message.sudo().reader_body),
        )
        res.attr(
            "subject",
            value=lambda message: message.sudo().with_context(lang=language).reader_subject,
            predicate=lambda message: bool(message.sudo().reader_subject),
        )

    def _deliver(self, event, partners, notice=None):
        """Deliver the notification to each partner on the channels they keep on, and run the push job at once for the
        pushes it queued."""
        self.ensure_one()
        deliveries = self.env[MODEL_PUSH_DELIVERY].sudo()
        for partner in partners:
            channels = self._channels_for(partner, event)
            visible = self._portal_visible_for(partner, event, CHANNEL_POPUP in channels)
            if not channels and not visible:
                self._log_undelivered(partner, event)
                continue
            notification = self._notification_for(
                partner, CHANNEL_POPUP in channels, visible, CHANNEL_EMAIL in channels
            )
            if CHANNEL_EMAIL in channels:
                self._queue_email(notification, partner, event, notice)
            elif CHANNEL_EMAIL not in channels and not partner.email:
                _logger.warning("Notification %s has no email address for partner %s", event.code, partner.id)
            if CHANNEL_PUSH in channels:
                deliveries |= self._queue_pushes(notification, partner)
            if CHANNEL_POPUP in channels:
                self._popup(partner)
        if deliveries:
            deliveries._run_now()

    @api.model
    def _event_partners(self, event, partners):
        collected = partners or self.env["res.partner"]
        recipients = self.env[MODEL_NOTIFICATION_EVENT_RECIPIENT].sudo().search([("event_id", "=", event.id)])
        people = self.env[MODEL_PERSON].sudo()
        for recipient in recipients:
            if recipient.role_id:
                people |= recipient.role_id.person_ids
            if recipient.department_id:
                people |= self.env[MODEL_PERSON].sudo().search([("department_id", "=", recipient.department_id.id)])
        collected |= people.user_id.partner_id
        return collected

    def _channels_for(self, partner, event):
        user = partner.user_ids[:1]
        popup, email, push = self._preferred_channels(user, event)
        if event.mandatory:
            popup = bool(user) and (popup or user.notification_type == "inbox")
            email = True
        if partner.email_bounced or not partner.email:
            if email and not partner.email:
                _logger.warning("Notification %s has no email address for partner %s", event.code, partner.id)
            email = False
        return _selected_channels(popup, email, push)

    def _preferred_channels(self, user, event):
        # A portal user's in-application channel is their portal, on by default besides the email Odoo gives them.
        popup = bool(user) and (user.share or user.notification_type == "inbox")
        email = (not user) or user.notification_type == "email"
        # Pushed once the person has a signed-in phone, until they turn the event's push off.
        push = bool(user) and bool(self.env[MODEL_MOBILE_DEVICE]._push_tokens(user))
        if not user:
            return popup, email, push
        preferences = (
            self.env[MODEL_NOTIFICATION_PREFERENCE]
            .sudo()
            .search([("user_id", "=", user.id), ("event_id", "=", event.id)])
        )
        for preference in preferences:
            popup, email, push = _apply_preference(preference, event, user, popup, email, push)
        return popup, email, push

    def _portal_visible_for(self, partner, event, popup):
        """True when the notice is shown in the portal to this recipient: a mandatory event always is, and any other
        event when the customer chose the portal. Only a recipient with a portal account can open it, so a contact
        without one has no viewer, whatever its email does. Any portal account of the contact makes it visible, whatever
        order its accounts are in."""
        if not partner.user_ids.filtered("share"):
            return False
        return bool(event.mandatory or popup)

    def _log_undelivered(self, partner, event):
        """Record that a mandatory notice reached nobody: the recipient has no portal account and no usable email."""
        if event.mandatory:
            self.env[MODEL_AUDIT_ENTRY]._log_event(
                "error",
                self.env._(
                    "Notice not delivered: %s has no portal account and no usable email address", partner.display_name
                ),
                self._audit_document(),
            )

    def _notification_for(self, partner, popup, visible=False, emailing=True):
        self.ensure_one()
        notification = (
            self.env[MODEL_MAIL_NOTIFICATION]
            .sudo()
            .search(
                [("mail_message_id", "=", self.id), ("res_partner_id", "=", partner.id)],
                limit=1,
            )
        )
        if notification:
            if visible and not notification.portal_visible:
                notification.write({"portal_visible": True})
            return notification
        user = partner.user_ids[:1]
        # A portal user reads the notice in the portal, which portal_visible marks; the notification stays Odoo's email
        # one, so Odoo records what happens to the email.
        inbox = popup and not (user and user.share)
        status = "ready"
        if inbox:
            status = "sent"
        elif visible and not emailing:
            # A notice shown in the portal whose email is not sent has no email to wait for.
            status = "canceled"
        return (
            self.env[MODEL_MAIL_NOTIFICATION]
            .sudo()
            .create(
                {
                    "mail_message_id": self.id,
                    "res_partner_id": partner.id,
                    "notification_type": "inbox" if inbox else "email",
                    "notification_status": status,
                    "portal_visible": visible,
                    # A notice e-mailed to one of the laboratory's people is read in their inbox, as Odoo marks its own
                    # e-mails, so it does not count among their unread notices. A customer's stays unread, which keeps
                    # it in the portal through the cleanup job.
                    "is_read": not inbox and bool(user) and not user.share,
                }
            )
        )

    def _popup(self, partner):
        """Show the notice in the person's open web client as Odoo shows an inbox message
        (``MailThread._notify_thread_by_inbox``): the bus message adds it to the inbox, raises the counter and pops it
        up, and a push reaches the browsers the person allowed notifications in."""
        user = partner.user_ids[:1]
        if not user or user.share:
            return
        Store(user, notification_type=INBOX_BUS_NOTIFICATION, notification_payload={"message_id": self.id}).add(
            self.with_user(user).with_context(allowed_company_ids=[]),
            "_store_message_fields",
            fields_params={"inbox_fields": True},
        )
        self._queue_browser_pushes(partner)

    def _queue_browser_pushes(self, partner):
        """Queue Odoo's browser push of the notice for Odoo's push job, as ``MailThread._notify_thread_by_web_push``
        builds it. The web client leaves its own pop-up to this push once the browser subscribed, and like Odoo it
        never pushes a notice to its author."""
        if partner == self.author_id:
            return
        thread = self.env[MODEL_MAIL_THREAD]
        devices, _private_key, _public_key = thread._web_push_get_partners_parameters(partner.ids)
        if not devices:
            return
        payload = json.dumps(thread._web_push_truncate_payload(thread._notify_by_web_push_prepare_payload(self)))
        self.env[MODEL_MAIL_PUSH].sudo().create(
            [{"mail_push_device_id": device.id, "payload": payload} for device in devices]
        )
        self.env.ref(WEB_PUSH_CRON)._trigger()

    def _queue_email(self, notification, partner, event, notice=None):
        if notification.mail_mail_id:
            return
        mail = (
            self.env["mail.mail"]
            .sudo()
            .create(
                {
                    **self._notice_email_values(partner, event, notice),
                    "email_to": partner.email,
                    "recipient_ids": [Command.link(persisted_id(partner))],
                    "mail_message_id": self.id,
                    "auto_delete": False,
                    "state": "outgoing",
                    "attachment_ids": [Command.link(persisted_id(attachment)) for attachment in self.attachment_ids],
                }
            )
        )
        notification.sudo().write({"mail_mail_id": mail.id})
        self.env[MODEL_SCHEDULED_JOB].queue("notifications.email", f"mail:{mail.id}", document=mail)

    def _queue_pushes(self, notification, partner):
        """The pushes of the notification queued for the phones of the partner's user."""
        deliveries = self.env[MODEL_PUSH_DELIVERY].sudo()
        user = partner.user_ids[:1]
        if not user:
            return deliveries
        for device in self.env[MODEL_MOBILE_DEVICE]._push_tokens(user):
            deliveries |= deliveries._queue({"notification_id": notification.id, "mobile_device_id": device.id})
        return deliveries

    def _audit_document(self):
        """The document the message is posted on, which the entries of its emails and pushes are written on."""
        self.ensure_one()
        if not self.res_id or self.model not in self.env:
            return None
        return dynamic_model(self.env, self.model).sudo().browse(self.res_id).exists() or None
