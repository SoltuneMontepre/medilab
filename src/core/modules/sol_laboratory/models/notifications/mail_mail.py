from email.utils import getaddresses
from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_MAIL_MAIL,
    MODEL_MAIL_NOTIFICATION,
    MODEL_RES_PARTNER,
)
from odoo.addons.sol_laboratory.constants.notifications import BREVO_CUSTOM_HEADER, BREVO_NOTIFICATION_TAG
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_mail_mail as MailMailBase
else:
    MailMailBase = object


# Email Gửi Đi
class MailMail(models.Model, MailMailBase):
    _inherit = MODEL_MAIL_MAIL

    if not TYPE_CHECKING:
        # True only for the link that confirms a corrected bounced address.
        email_confirmation = fields.Boolean(default=False, copy=False)
        # The subject the email's one recipient reads, in their language; the message it shares keeps its own.
        notice_subject = fields.Char(copy=False)
        # The address a reply to the email reaches, such as the salesperson of the customer's order.
        notice_reply_to = fields.Char(copy=False)

    def send(self, auto_commit=False, raise_exception=False, post_send_callback=None):
        blocked = self.filtered(lambda mail: not mail.email_confirmation and mail._has_bounced_recipient())
        if blocked:
            entries = self.env[MODEL_AUDIT_ENTRY]
            for mail in blocked:
                entries._log_event(
                    "error",
                    self.env._("Email not sent because the recipient's address is bounced."),
                    mail.mail_message_id._audit_document(),
                )
            blocked.sudo().write(
                {
                    "state": "cancel",
                    "failure_reason": self.env._("The recipient's email address must be confirmed before sending."),
                }
            )
        allowed = self - blocked
        if not allowed:
            return None
        return super(MailMail, allowed).send(
            auto_commit=auto_commit,
            raise_exception=raise_exception,
            post_send_callback=post_send_callback,
        )

    def _prepare_outgoing_list(self, mail_server=False, doc_to_followers=None):
        # A notice's email is written for its one recipient. Its subject and reply address are its own, since the
        # subject and reply address of the email are those of the message every recipient shares.
        emails = super()._prepare_outgoing_list(mail_server=mail_server, doc_to_followers=doc_to_followers)
        # Odoo sends one copy to the address line and one to each recipient, so an email addressed to its recipient
        # both ways leaves once, as the recipient's.
        covered = {address for email in emails if email["partner_id"] for address in email["email_to_normalized"]}
        emails = [
            email
            for email in emails
            if email["partner_id"]
            or not email["email_to_normalized"]
            or not set(email["email_to_normalized"]) <= covered
        ]
        event = self.sudo().mail_message_id.subtype_id
        notifications = self._notification_per_partner()
        for email in emails:
            # Brevo returns the header in its webhook events, so an event finds the recipient's notification without
            # relying on Brevo keeping Odoo's Message-ID. The headers are shared by the email's copies.
            if notification := notifications.get(email["partner_id"]):
                email["headers"] = {
                    **email["headers"],
                    BREVO_CUSTOM_HEADER: f"{BREVO_NOTIFICATION_TAG}{notification.id}",
                }
            if self.notice_subject:
                email["subject"] = self.notice_subject
            elif not self.subject and event:
                # An email queued before notices had subjects of their own is titled with its event, in the
                # recipient's language.
                lang = (email["partner_id"] or self.recipient_ids[:1]).lang
                email["subject"] = event.with_context(lang=lang or self.env.lang).name
            if self.notice_reply_to:
                email["reply_to"] = self.notice_reply_to
        return emails

    def _notification_per_partner(self):
        """The notification of each recipient this email was queued for."""
        notifications = self.env[MODEL_MAIL_NOTIFICATION].sudo().search([("mail_mail_id", "=", self.id)])
        return {notification.res_partner_id: notification for notification in notifications}

    def _sent_note(self):
        """The audit note of the sent email in a language, as a function of the language: the subject its recipient
        read, or else its event."""
        subject, event = self.subject, self.sudo().mail_message_id.subtype_id

        def note(lang):
            return self.with_context(lang=lang).env._(
                "Email sent: %s", subject or event.with_context(lang=lang).name or ""
            )

        return note

    def _not_sent_note(self, reason, failure_type):
        """The audit note of an email the mail server refused, as a function of the language. Without a reason, Odoo's
        failure type is shown by its label, not its code."""

        def note(lang):
            env = self.with_context(lang=lang).env
            types = dict(env[MODEL_MAIL_NOTIFICATION]._fields["failure_type"]._description_selection(env))
            return env._("Email not sent: %s", reason or types.get(failure_type, failure_type))

        return note

    def _has_bounced_recipient(self):
        self.ensure_one()
        if any(self.recipient_ids.mapped("email_bounced")):
            return True
        addresses = {email.strip().lower() for _name, email in getaddresses([self.email_to or ""]) if email}
        return bool(
            addresses
            and self.env[MODEL_RES_PARTNER]
            .sudo()
            .search_count([("email_bounced", "=", True), ("email", "in", list(addresses))])
        )

    def _postprocess_sent_message(self, success_pids, success_emails, failure_reason=False, failure_type=None):
        # Every email leaves through the mail server, Brevo in production. It is recorded before Odoo deletes a sent
        # email.
        entries = self.env[MODEL_AUDIT_ENTRY]
        for mail in self:
            document = mail.mail_message_id._audit_document()
            if failure_type and not success_pids and not success_emails:
                entries._log_event(
                    "error", in_every_language(self.env, mail._not_sent_note(failure_reason, failure_type)), document
                )
            else:
                entries._log_event("integration", in_every_language(self.env, mail._sent_note()), document)
        return super()._postprocess_sent_message(
            success_pids, success_emails, failure_reason=failure_reason, failure_type=failure_type
        )
