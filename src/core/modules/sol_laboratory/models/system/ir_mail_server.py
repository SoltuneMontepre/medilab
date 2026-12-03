import logging
import os
from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.mail import email_domain_extract, email_normalize

from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY, MODEL_IR_MAIL_SERVER, MODEL_MAIL_MAIL
from odoo.addons.sol_laboratory.constants.notifications import (
    BREVO_ALLOWED_RECIPIENTS,
    BREVO_SMTP_HOST,
    BREVO_SMTP_PASSWORD,
    BREVO_SMTP_PORT,
    BREVO_SMTP_USER,
)
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_mail_server as IrMailServerBase
else:
    IrMailServerBase = object

_logger = logging.getLogger(__name__)

STARTTLS_PORT = 587
IMPLICIT_SSL_PORT = 465
# Set on an SMTP connection: True when it is Brevo's.
BREVO_SESSION = "medilab_brevo"
# Set in the context to connect to the odoo.conf server even when Brevo is configured.
SKIP_BREVO = "medilab_skip_brevo"


# Máy Chủ Thư
class IrMailServer(models.Model, IrMailServerBase):
    _inherit = MODEL_IR_MAIL_SERVER

    def _connect__(  # ruff: ignore[bad-dunder-method-name]
        self,
        host=None,
        port=None,
        user=None,
        password=None,
        encryption=None,
        smtp_from=None,
        ssl_certificate=None,
        ssl_private_key=None,
        smtp_debug=False,
        mail_server_id=None,
        allow_archived=False,
    ):
        """Use Brevo from the environment when no outgoing server is stored.

        The password is passed only to Odoo's SMTP connection. It is not written on a mail server
        row and it is not copied into the process-wide configuration, so another company is not
        left with these settings after this connection.
        """
        route = None if host or mail_server_id else self._brevo_route(smtp_from)
        if route:
            # Odoo chooses the sender for the odoo.conf from_filter only when it is given no host.
            (host, port, user, password, encryption), smtp_from = route
            _logger.info("Brevo SMTP host is configured")
        connection = super()._connect__(
            host=host,
            port=port,
            user=user,
            password=password,
            encryption=encryption,
            smtp_from=smtp_from,
            ssl_certificate=ssl_certificate,
            ssl_private_key=ssl_private_key,
            smtp_debug=smtp_debug,
            mail_server_id=mail_server_id,
            allow_archived=allow_archived,
        )
        if connection is not None:
            setattr(connection, BREVO_SESSION, bool(route))
        return connection

    @api.model
    def send_email(
        self,
        message,
        mail_server_id=None,
        smtp_server=None,
        smtp_port=None,
        smtp_user=None,
        smtp_password=None,
        smtp_encryption=None,
        smtp_ssl_certificate=None,
        smtp_ssl_private_key=None,
        smtp_debug=False,
        smtp_session=None,
    ):
        """Send an email that Brevo would relay to a recipient outside BREVO_ALLOWED_RECIPIENTS through the
        odoo.conf server instead, and record that it was held back."""
        if self._brevo_holds_back(message, mail_server_id, smtp_server, smtp_session):
            message_id = super(IrMailServer, self.with_context(**{SKIP_BREVO: True})).send_email(message)
            self.env[MODEL_AUDIT_ENTRY]._log_event(
                "integration", in_every_language(self.env, self._held_back_note), self._held_back_document(message)
            )
            return message_id
        return super().send_email(
            message,
            mail_server_id=mail_server_id,
            smtp_server=smtp_server,
            smtp_port=smtp_port,
            smtp_user=smtp_user,
            smtp_password=smtp_password,
            smtp_encryption=smtp_encryption,
            smtp_ssl_certificate=smtp_ssl_certificate,
            smtp_ssl_private_key=smtp_ssl_private_key,
            smtp_debug=smtp_debug,
            smtp_session=smtp_session,
        )

    def _brevo_holds_back(self, message, mail_server_id, smtp_server, smtp_session):
        """Whether the email would go through Brevo while one of its recipients is not allowed."""
        allowed = self._brevo_allowed_recipients()
        if not allowed:
            return False
        if smtp_session is not None:
            through_brevo = getattr(smtp_session, BREVO_SESSION, False)
        else:
            through_brevo = not mail_server_id and not smtp_server and bool(self._brevo_route(message["From"]))
        if not through_brevo:
            return False
        recipients = [email_normalize(address, strict=False) for address in self._prepare_smtp_to_list(message, None)]
        return not all(self._brevo_allows(recipient, allowed) for recipient in recipients)

    def _brevo_allowed_recipients(self):
        """The addresses and @domain entries of BREVO_ALLOWED_RECIPIENTS, lowercased. Empty allows everyone."""
        value = os.environ.get(BREVO_ALLOWED_RECIPIENTS) or ""
        return {entry.strip().lower() for entry in value.split(",") if entry.strip()}

    def _brevo_allows(self, recipient, allowed):
        if not recipient:
            return False
        return recipient in allowed or f"@{email_domain_extract(recipient)}" in allowed

    def _held_back_document(self, message):
        """The document of the queued email the message was built from, which its audit entries are written on."""
        mail = self.env[MODEL_MAIL_MAIL].sudo().search([("message_id", "=", message["Message-Id"])], limit=1)
        return mail.mail_message_id._audit_document() if mail.mail_message_id else None

    def _held_back_note(self, lang):
        return self.with_context(lang=lang).env._(
            "Email not relayed through Brevo: a recipient is not in the allowed recipients. It went to the default "
            "mail server."
        )

    def _brevo_route(self, smtp_from):
        """Brevo's connection settings and the sender Odoo chose, when an email from the address goes through Brevo:
        Brevo is configured and no outgoing server is stored for the address."""
        connection = None if self.env.context.get(SKIP_BREVO) else self._brevo_connection()
        if not connection:
            return None
        stored, sender = self._find_mail_server(smtp_from)
        return None if stored else (connection, sender)

    def _brevo_connection(self):
        """Host, port, user, password and encryption from the environment, or nothing."""
        host = os.environ.get(BREVO_SMTP_HOST)
        if not host:
            return None
        port = self._brevo_port(os.environ.get(BREVO_SMTP_PORT))
        # 465 is implicit TLS. 587, the default, asks for STARTTLS after the connection opens.
        encryption = "ssl" if port == IMPLICIT_SSL_PORT else "starttls"
        return (
            host,
            port,
            os.environ.get(BREVO_SMTP_USER) or None,
            os.environ.get(BREVO_SMTP_PASSWORD) or None,
            encryption,
        )

    def _brevo_port(self, value):
        if not value:
            return STARTTLS_PORT
        try:
            return int(value)
        except ValueError as error:
            raise UserError(self.env._("BREVO_SMTP_PORT must be a port number.")) from error
