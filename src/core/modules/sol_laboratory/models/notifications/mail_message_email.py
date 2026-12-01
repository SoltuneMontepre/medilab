from typing import TYPE_CHECKING
from urllib.parse import urlencode

from markupsafe import Markup

from odoo import api, models
from odoo.tools import formataddr, html2plaintext

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_MAIL_SERVER,
    MODEL_IR_QWEB,
    MODEL_MAIL_MESSAGE,
    MODEL_RES_LANG,
    MODEL_RES_PARTNER,
    MODEL_RES_USERS,
)
from odoo.addons.sol_laboratory.constants.notifications import VIETNAM_ZONE
from odoo.addons.sol_laboratory.services.staff_language import staff_lang

if TYPE_CHECKING:
    from medilab_model_types import Model_mail_message as MailMessageBase
else:
    MailMessageBase = object

EMAIL_TEMPLATE = "sol_laboratory.notification_email"
# The MediLab mark, shown when the company has no logo of its own.
FALLBACK_LOGO = "/sol_laboratory/static/description/icon.png"
PREFERENCES_PATH = "/odoo/action-sol_laboratory.action_medilab_notification_preference"
# The fields that name the person in charge of a document, in the order they are looked for.
RESPONSIBLE_FIELDS = ("user_id", "invoice_user_id")
PREHEADER_LENGTH = 140


def _html(text):
    """The text of a notice as HTML: a message body is already HTML, a sentence becomes a paragraph."""
    if isinstance(text, Markup):
        return text
    return Markup("<p>%s</p>") % (text or "")


# Thông Báo
class MailMessageEmail(models.Model, MailMessageBase):
    _inherit = MODEL_MAIL_MESSAGE

    @api.model
    def _is_customer(self, partner):
        """True for a contact who is not one of the laboratory's people: a customer or another outside contact."""
        return not partner.user_ids.filtered(lambda user: not user.share)

    @api.model
    def _recipient_env(self, partner):
        """The environment that writes for a recipient: in their language and time zone. Staff without a language read
        the staff language, and anyone else the company's."""
        user = partner.user_ids[:1]
        lang = partner.lang
        if not (lang and self.env[MODEL_RES_LANG]._get_data(code=lang).id):
            if self._is_customer(partner):
                lang = self.env.company.partner_id.lang or self.env.lang
            else:
                lang = staff_lang(self.env)
        tz = (user and user.tz) or partner.tz or self.env.company.partner_id.tz or VIETNAM_ZONE
        return self.env(context=dict(self.env.context, lang=lang, tz=tz))

    def _notice_email_values(self, partner, event, notice=None):
        """The subject, sender, reply address and body of the email that tells one recipient of this notice, written in
        their language."""
        self.ensure_one()
        message = self.with_env(self._recipient_env(partner)).sudo()
        document = message._audit_document()
        body = (notice or {}).get("body")
        text = body(message.env) if callable(body) else body or message.body
        title = event.with_env(message.env).name or ""
        reference = (notice or {}).get("reference") or message._notice_reference(document)
        customer = self._is_customer(partner)
        responsible = message._notice_responsible(document) if customer else message.env[MODEL_RES_USERS]
        button = message._notice_button(partner, event, document, customer)
        values = {
            "notice_subject": " – ".join(part for part in (title, reference) if part),
            "body_html": message._render_notice_email(
                {
                    "title": title,
                    "reference": reference,
                    "body": _html(text),
                    "facts": message._notice_facts(document) if customer else [],
                    "button": button,
                    "customer": customer,
                    "greeting": partner.name if customer else False,
                    "responsible": responsible,
                }
            ),
            "email_from": message._notice_sender(),
        }
        values["notice_reply_to"] = responsible.email_formatted if responsible.email else values["email_from"]
        return values

    @api.model
    def _notice_sender(self):
        """The company, by name, at its address; without one, at the address the mail server sends from."""
        company = self.env.company
        address = (
            company.email
            or self.env[MODEL_IR_MAIL_SERVER].sudo()._get_default_from_address()
            or self.env.user.email
            or "notifications@localhost"
        )
        return formataddr((company.name or "", address))

    @api.model
    def _notice_reference(self, document):
        """How the subject of an email names the document a notice is about. A notice about a person names nothing."""
        if not document or document._name == MODEL_RES_PARTNER:
            return ""
        reference = getattr(document, "_email_reference", None)
        return (reference() if reference else document.display_name) or ""

    @api.model
    def _notice_facts(self, document):
        """The label and value of each detail a customer's email sums up, as the document gives them."""
        facts = getattr(document, "_email_facts", None) if document else None
        return facts() if facts else []

    @api.model
    def _notice_responsible(self, document):
        """The laboratory's person in charge of the document, who signs a customer's email and receives the replies."""
        users = self.env[MODEL_RES_USERS]
        if not document:
            return users
        for name in RESPONSIBLE_FIELDS:
            field = document._fields.get(name)
            user = document[name] if field and field.comodel_name == MODEL_RES_USERS else users
            # OdooBot and the system's other technical users sign nothing.
            if user and user.active and not user.share and not user._is_superuser():
                return user
        return users

    @api.model
    def _notice_button(self, partner, event, document, customer):
        """The button that opens the document: in the customer portal for a customer with a portal account, when the
        document has a page there, and in the application for the laboratory's people."""
        if not document or document._name == MODEL_RES_PARTNER:
            return False
        base_url = document.get_base_url()
        if customer:
            path = document["access_url"] if "access_url" in document._fields else ""
            if not (partner.user_ids.filtered("share") and path and path.startswith("/")):
                return False
            url = f"{base_url}{path}"
        else:
            url = f"{base_url}/mail/view?{urlencode({'model': document._name, 'res_id': document.id})}"
        return {"label": self._notice_button_label(event, customer), "url": url}

    @api.model
    def _notice_button_label(self, event, customer):
        """The words of the button of an event's email."""
        return self.env._("View in the customer portal") if customer else self.env._("Open document")

    @api.model
    def _render_notice_email(self, values):
        """The email in MediLab's layout, in the language of the environment. ``values`` gives its title, reference,
        body, facts, button, greeting and responsible person, and whether it is for a customer."""
        company = self.env.company
        base_url = company.get_base_url()
        responsible = values.get("responsible") or self.env[MODEL_RES_USERS]
        customer = values.get("customer", False)
        contact = responsible.partner_id or company.partner_id
        full = {
            "title": "",
            "reference": "",
            "facts": [],
            "button": False,
            **values,
            "company": company,
            "logo_url": f"{base_url}/logo.png?company={company.id}" if company.logo else f"{base_url}{FALLBACK_LOGO}",
            "address": ", ".join(
                part
                for part in (
                    company.street,
                    company.street2,
                    company.city,
                    company.state_id.name,
                    company.country_id.name,
                )
                if part
            ),
            "company_contact": " · ".join(part for part in (company.phone, company.email, company.website) if part),
            "greeting": values.get("greeting") and self.env._("Dear %s,", values["greeting"]),
            "signature": customer and (responsible.name or company.name),
            "signature_contact": " · ".join(part for part in (responsible.phone, responsible.email) if part),
            "contact": customer and not values.get("button") and self._notice_contact(contact),
            "preferences_url": not customer and values.get("preferences", True) and f"{base_url}{PREFERENCES_PATH}",
            "preheader": html2plaintext(values.get("body") or "")[:PREHEADER_LENGTH],
        }
        return self.env[MODEL_IR_QWEB]._render(EMAIL_TEMPLATE, full, minimal_qcontext=True, lang=self.env.lang)

    @api.model
    def _notice_contact(self, contact):
        """The sentence that tells a customer who cannot open the document whom to ask."""
        ways = [way for way in (contact.phone, contact.email) if way]
        if not ways:
            return self.env._("If you have any questions, contact %s.", contact.name)
        return self.env._(
            "If you have any questions, contact %(name)s: %(ways)s.", name=contact.name, ways=", ".join(ways)
        )
