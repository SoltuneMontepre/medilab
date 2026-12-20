from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACTOR, MODEL_SUBCONTRACTOR_CONTACT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontractor_contact as SubcontractorContactBase
else:
    SubcontractorContactBase = object

RES_PARTNER = "res.partner"
# The fields of a contact person the wizard writes, and nothing else.
PERSON_FIELDS = ("name", "function", "phone", "email")


# Người Liên Hệ Của Thầu Phụ
class SubcontractorContact(models.TransientModel, SubcontractorContactBase):
    _name = MODEL_SUBCONTRACTOR_CONTACT
    _description = "Add a Subcontractor's Contact Person"

    if not TYPE_CHECKING:
        # The subcontractor the person works for.
        subcontractor_id = fields.Many2one(MODEL_SUBCONTRACTOR, required=True, ondelete="cascade")
        # The contact person being changed; empty when one is added.
        contact_id = fields.Many2one(RES_PARTNER, ondelete="cascade")
        # The person's name.
        name = fields.Char(required=True)
        # The person's job position.
        function = fields.Char(string="Job Position")
        # The person's phone number.
        phone = fields.Char()
        # The person's e-mail address.
        email = fields.Char()
        # True when the person becomes the subcontractor's default contact person.
        make_default = fields.Boolean(string="Default Contact Person")

    @api.model
    def default_get(self, fields):
        values = super().default_get(fields)
        subcontractor = self.env[MODEL_SUBCONTRACTOR].browse(values.get("subcontractor_id")).sudo()
        person = self.env[RES_PARTNER].browse(values.get("contact_id")).sudo()
        if subcontractor and subcontractor._is_own_contact(person):
            values.update({name: person[name] for name in PERSON_FIELDS})
            values["make_default"] = subcontractor.contact_person_id == person
        return values

    def action_add(self):
        """Create the contact person under the subcontractor's company with the subcontractor's edit permission, which
        Odoo's contact rights would otherwise keep to administrators."""
        self.ensure_one()
        subcontractor = self.subcontractor_id
        subcontractor._check_permission("edit")
        person = (
            self.env[RES_PARTNER]
            .sudo()
            .create(
                {
                    **self._person_values(),
                    "parent_id": subcontractor.sudo().partner_id.id,
                    "type": "contact",
                    "is_company": False,
                }
            )
        )
        if self.make_default:
            subcontractor.contact_person_id = person
        return {"type": "ir.actions.act_window_close"}

    def action_save(self):
        """Change a contact person of the subcontractor's company with the same permission as adding one."""
        self.ensure_one()
        subcontractor = self.subcontractor_id
        subcontractor._check_permission("edit")
        person = self.contact_id.sudo()
        if not subcontractor.sudo()._is_own_contact(person):
            raise UserError(
                self.env._(
                    "%(person)s is not a contact person of %(subcontractor)s.",
                    person=person.display_name,
                    subcontractor=subcontractor.display_name,
                )
            )
        person.write(self._person_values())
        if self.make_default:
            subcontractor.contact_person_id = person
        return {"type": "ir.actions.act_window_close"}

    def _person_values(self):
        return {name: self[name] for name in PERSON_FIELDS}
