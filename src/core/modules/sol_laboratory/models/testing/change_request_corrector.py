from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST_CORRECTOR, MODEL_DEPARTMENT, MODEL_PERSON

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request_corrector as ChangeRequestCorrectorBase
else:
    ChangeRequestCorrectorBase = object


# Người Sửa Có Thể Chọn: a person of the department testing a result, offered as its corrector to whoever raises a change
# request, who may not read the department's people.
class ChangeRequestCorrector(models.TransientModel, ChangeRequestCorrectorBase):
    _name = MODEL_CHANGE_REQUEST_CORRECTOR
    _description = "Person Who May Correct"
    _order = "name, id"

    if not TYPE_CHECKING:
        # The department testing the result.
        department_id = fields.Many2one(MODEL_DEPARTMENT, required=True, ondelete="cascade")
        # The person offered.
        person_id = fields.Many2one(MODEL_PERSON, required=True, ondelete="cascade")
        # The person's name, shown in the choice.
        name = fields.Char(required=True)

    @api.model
    def _offer(self, department):
        """The current user's choices of the department's people, kept from an earlier dialog and refreshed so they
        outlive this one."""
        if not department:
            return self.browse()
        people = self.env[MODEL_PERSON].sudo().search([("department_id", "=", department.id)])
        choices = self.search([("department_id", "=", department.id), ("create_uid", "=", self.env.uid)])
        choices.filtered(lambda choice: choice.person_id not in people).unlink()
        choices = choices.exists()
        for choice in choices:
            choice.name = choice.person_id.sudo().name
        missing = people - choices.person_id
        return choices | self.create(
            [{"department_id": department.id, "person_id": person.id, "name": person.name} for person in missing]
        )

    @api.model
    def _choice(self, department, person):
        """The current user's choice of the person in the department, after offering every person of it; empty without
        a person."""
        offered = self._offer(department)
        return offered.filtered(lambda choice: person and choice.person_id == person)[:1]
