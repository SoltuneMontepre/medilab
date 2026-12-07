from typing import TYPE_CHECKING

from odoo import api, models
from odoo.tools import html2plaintext, plaintext2html

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_PAYMENT,
    MODEL_NOTIFICATION_CONTACT,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_commerce.constants.notifications import PAYMENT_EVENTS
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE

if TYPE_CHECKING:
    from medilab_model_types import Model_mail_message as MailMessageBase
else:
    MailMessageBase = object


# Thông Báo
class MailMessage(models.Model, MailMessageBase):
    _inherit = MODEL_MAIL_MESSAGE

    def _store_extra_fields(self, res, *, format_reply):
        super()._store_extra_fields(res, format_reply=format_reply)
        note = self.env.ref("mail.mt_note")
        res.attr(
            "body",
            value=lambda message: message._commerce_creation_body(),
            predicate=lambda message: (
                message.model in (MODEL_SALE_ORDER, MODEL_ACCOUNT_PAYMENT)
                and message.is_internal
                and message.message_type == "notification"
                and message.subtype_id == note
            ),
        )

    def _commerce_creation_body(self):
        """Display the system creation note in the reader's language, including notes already logged by Odoo."""
        self.ensure_one()
        if not self.res_id or not self.body:
            return self.body
        model = MODEL_SALE_ORDER if self.model == MODEL_SALE_ORDER else MODEL_ACCOUNT_PAYMENT
        document = self.env[model].browse(self.res_id)
        stored = html2plaintext(self.body).strip()
        if any(
            stored == document.with_context(lang=language)._creation_message()
            for language, _name in self.env["res.lang"].get_installed()
        ):
            return plaintext2html(document._creation_message())
        return self.body

    @api.model
    def _event_partners(self, event, partners):
        """Send a customer's event to the contact its business chose, when it chose one.

        A mandatory event still reaches the contact the document names."""
        collected = super()._event_partners(event, partners)
        routes = (
            self.env[MODEL_NOTIFICATION_CONTACT]
            .sudo()
            .search([("event_id", "=", event.id), ("partner_id", "in", collected.commercial_partner_id.ids)])
        )
        for route in routes.filtered(lambda route: bool(route.contact_id.active and route.contact_id.email)):
            replaced = collected.filtered(
                lambda partner, route=route: partner.commercial_partner_id == route.partner_id
            )
            collected = (collected if event.mandatory else collected - replaced) | route.contact_id
        return collected

    @api.model
    def _notice_button_label(self, event, customer):
        """A customer's email that asks for a payment opens its page in the portal to pay."""
        if customer and event.code in PAYMENT_EVENTS:
            return self.env._("Pay")
        return super()._notice_button_label(event, customer)
