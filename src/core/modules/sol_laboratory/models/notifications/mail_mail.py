from email.utils import getaddresses
from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_MAIL_MAIL,
    MODEL_MAIL_NOTIFICATION,
    MODEL_RES_PARTNER,
)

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
        for email in emails:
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

    def _has_bounced_recipient(self):
        self.ensure_one()
        if any(self.recipient_ids.mapped("email_bounced")):
            return True
        addresses = {email.strip().lower() for _name, email in getaddresses([self.email_to or ""]) if email}
        return bool(
            addresses
            and self.env[MODEL_RES_PARTNER].sudo().search_count(
                [("email_bounced", "=", True), ("email", "in", list(addresses))]
            )
        )

    def _postprocess_sent_message(self, success_pids, success_emails, failure_reason=False, failure_type=None):
        # Every email leaves through the mail server, Brevo in production. It is recorded before Odoo deletes a sent
        # email.
        entries = self.env[MODEL_AUDIT_ENTRY]
        for mail in self:
            document = mail.mail_message_id._audit_document()
            if failure_type and not success_pids and not success_emails:
                # Without a reason, Odoo's failure type is shown by its label, not its code.
                types = dict(self.env[MODEL_MAIL_NOTIFICATION]._fields["failure_type"]._description_selection(self.env))
                reason = failure_reason or types.get(failure_type, failure_type)
                entries._log_event("error", self.env._("Email not sent: %s", reason), document)
            else:
                entries._log_event(
                    "integration",
                    self.env._("Email sent: %s", mail.subject or mail.mail_message_id.subtype_id.name or ""),
                    document,
                )
        return super()._postprocess_sent_message(
            success_pids, success_emails, failure_reason=failure_reason, failure_type=failure_type
        )
