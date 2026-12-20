from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.audit import MASK_PERSONAL
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_REQUEST_PARTY,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_request_party as RequestPartyBase
else:
    RequestPartyBase = object


# Bên Đứng Tên
class RequestParty(models.Model, RequestPartyBase):
    _name = MODEL_REQUEST_PARTY
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Request Party"
    # Parties are created with the order or the test request that holds them, and copied with full rights.
    _permission_actions = ("read", "edit")

    if not TYPE_CHECKING:
        # The name of the company or person the document is made out to.
        name = fields.Char(index="trigram")
        # The address printed under the name, on one or more lines.
        address = fields.Text(audit_mask=MASK_PERSONAL)
        # The party's tax ID.
        vat = fields.Char(string="Tax ID", audit_mask=MASK_PERSONAL)
        # The person to contact about the document.
        contact_name = fields.Char(string="Contact")
        # The phone number to reach the party on.
        phone = fields.Char(audit_mask=MASK_PERSONAL)
        # The e-mail address to reach the party at.
        email = fields.Char(string="E-mail", audit_mask=MASK_PERSONAL)

    @api.model
    def _values_of(self, customer, contact):
        """A party's details taken from a customer: its name, address and tax ID, and the person of it to contact,
        whose phone and e-mail are used, or else the customer's."""
        company = customer.commercial_partner_id
        address = (line.strip() for line in company._display_address(without_name=True).splitlines())
        person = contact if contact.commercial_partner_id == company and contact != company else contact.browse()
        return {
            "name": company.name,
            "address": "\n".join(filter(None, address)) or False,
            "vat": company.vat or False,
            "contact_name": person.name or False,
            "phone": person.phone or company.phone or False,
            "email": person.email or company.email or False,
        }

    def _missing_for_report(self):
        """The labels of the details a report cannot be made out without: the name and the address."""
        self.ensure_one()
        labels = self.fields_get(["name", "address"], ["string"])
        return [labels[name]["string"] for name in ("name", "address") if not (self[name] or "").strip()]

    def _one_line_address(self):
        self.ensure_one()
        return ", ".join(line.strip() for line in (self.address or "").splitlines() if line.strip())
