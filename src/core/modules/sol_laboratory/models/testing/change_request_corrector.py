from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST_CORRECTOR,
    MODEL_PERSON,
    MODEL_TEST_RESULT,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request_corrector as ChangeRequestCorrectorBase
else:
    ChangeRequestCorrectorBase = object


# Người Sửa Có Thể Chọn: a person who may correct a result, offered as its corrector to whoever raises a change request,
# who may not read people.
class ChangeRequestCorrector(models.TransientModel, ChangeRequestCorrectorBase):
    _name = MODEL_CHANGE_REQUEST_CORRECTOR
    _description = "Person Who May Correct"
    _order = "name, id"

    if not TYPE_CHECKING:
        # The result to correct.
        result_id = fields.Many2one(MODEL_TEST_RESULT, required=True, ondelete="cascade")
        # The person offered.
        person_id = fields.Many2one(MODEL_PERSON, required=True, ondelete="cascade")
        # The person's name, shown in the choice.
        name = fields.Char(required=True)

    @api.model
    def _offer(self, result):
        """The current user's choices of the people who may correct the result, kept from an earlier dialog and
        refreshed so they outlive this one."""
        if not result:
            return self.browse()
        people = result.sudo()._correctors()
        choices = self.search([("result_id", "=", result.id), ("create_uid", "=", self.env.uid)])
        choices.filtered(lambda choice: choice.person_id not in people).unlink()
        choices = choices.exists()
        for choice in choices:
            choice.name = choice.person_id.sudo().name
        missing = people - choices.person_id
        return choices | self.create(
            [{"result_id": result.id, "person_id": person.id, "name": person.name} for person in missing]
        )

    @api.model
    def _choice(self, result, person):
        """The current user's choice of the person for the result, after offering everyone who may correct it; empty
        without a person."""
        offered = self._offer(result)
        return offered.filtered(lambda choice: person and choice.person_id == person)[:1]
