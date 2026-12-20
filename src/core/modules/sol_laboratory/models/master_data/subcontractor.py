from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_CODE_MIXIN,
    MODEL_CONTACT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION_MIXIN,
    MODEL_SUBCONTRACTOR,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontractor as SubcontractorBase
else:
    SubcontractorBase = object

RES_PARTNER = "res.partner"


# Thầu Phụ
class Subcontractor(models.Model, SubcontractorBase):
    _name = MODEL_SUBCONTRACTOR
    _inherit = [
        MODEL_PERMISSION_MIXIN,
        MODEL_LOCK_MIXIN,
        MODEL_ARCHIVE_MIXIN,
        MODEL_CODE_MIXIN,
        MODEL_CONTACT_MIXIN,
        MODEL_AUDIT_MIXIN,
    ]
    _inherits = {RES_PARTNER: "partner_id"}
    _description = "Subcontractor"
    _order = "code"
    _rec_names_search = ("name", "code")
    _permission_actions = ("create", "edit", "archive")
    # The subcontractor's permissions govern it, not Odoo's contact rights, which only administrators hold.
    _check_inherits_access = False
    _contact_fields = ("name", "vat", "street", "city", "country_id", "phone", "email")

    if not TYPE_CHECKING:
        # Unique code of the subcontractor, such as TP.0001; filled from a sequence when left empty.
        code = fields.Char(required=True, copy=False, index="trigram")
        # The company contact of the subcontractor, which holds its name, address and people.
        partner_id = fields.Many2one(RES_PARTNER, required=True, ondelete="restrict")
        # The person the laboratory deals with by default; usually one of the company's people, but any person contact is allowed.
        contact_person_id = fields.Many2one(
            RES_PARTNER, ondelete="set null", index=True, domain=[("is_company", "=", False)]
        )
        # True when the default contact person is archived; a dispatch to the subcontractor is not sent until another is
        # chosen.
        contact_person_archived = fields.Boolean(compute="_compute_contact_people")
        # The subcontractor's own contact people, in use.
        contact_ids = fields.Many2many(RES_PARTNER, string="Contact People", compute="_compute_contact_people")
        # Number of the subcontractor's accreditation certificate, such as VILAS 123, kept for the record; the contract
        # governs outsourcing.
        accreditation_number = fields.Char()
        # Date the accreditation certificate expires, kept for the record; empty when it does not expire.
        accreditation_expiry = fields.Date()
        # Reference of the contract between the laboratory and the subcontractor.
        contract_reference = fields.Char()
        # The ways of testing the subcontractor tests, which name the parameters it does for the laboratory.
        parameter_method_ids = fields.One2many(MODEL_PARAMETER_METHOD, "subcontractor_id", string="Ways of Testing")
        # Free notes about working with the subcontractor.
        note = fields.Text()
        # False when the laboratory no longer uses the subcontractor.
        active = fields.Boolean(default=True)

    _code_unique = models.Constraint("UNIQUE(code)", "The code of a subcontractor must be unique.")
    _partner_unique = models.Constraint("UNIQUE(partner_id)", "This company is already a subcontractor.")

    @api.depends("contact_person_id", "partner_id")
    def _compute_contact_people(self):
        for subcontractor in self:
            company = subcontractor.sudo()
            contact = company.contact_person_id
            subcontractor.contact_person_archived = bool(contact) and not contact.active
            subcontractor.contact_ids = company.partner_id.child_ids.filtered(lambda partner: not partner.is_company)

    def _is_own_contact(self, person):
        """True when the person is one of the subcontractor's own contact people, not its company or another's."""
        self.ensure_one()
        return bool(person) and not person.is_company and person.parent_id == self.partner_id

    def _can_be_chosen(self):
        """True for a subcontractor in use, which its contract lets the laboratory outsource to; False for none."""
        return bool(self.sudo().active)
