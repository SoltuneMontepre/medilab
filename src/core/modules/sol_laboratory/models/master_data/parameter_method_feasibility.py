from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.feasibility import (
    REASON_CANNOT_PERFORM_YET,
    REASON_NO_EQUIPMENT,
    REASON_SUBCONTRACTOR_UNAVAILABLE,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_parameter_method as ParameterMethodFeasibilityBase
else:
    ParameterMethodFeasibilityBase = object


# Cách Thử: whether the laboratory can test by the way now, for an order's feasibility check.
class ParameterMethodFeasibility(models.Model, ParameterMethodFeasibilityBase):
    _inherit = MODEL_PARAMETER_METHOD

    def _unavailable_reasons(self, sample_type=None):
        """Why the way cannot be tested now on the sample type, as (reason group, message) pairs, the first that
        applies first; empty when it can. Beyond what decides whether customers may order it, an in-house way needs a
        person of its department authorized for its parameter, and a duration when no machine runs its method."""
        self.ensure_one()
        way = self.sudo()
        reasons = []
        if sample_type is not None and not way._applicability(sample_type):
            reasons.append((REASON_CANNOT_PERFORM_YET, self.env._("It does not apply to the sample type.")))
        message = way._unavailable_reason()
        if message:
            reasons.append((REASON_SUBCONTRACTOR_UNAVAILABLE if way.subcontractor_id else REASON_NO_EQUIPMENT, message))
        if way.subcontractor_id:
            return reasons
        people = (
            self.env[MODEL_PARAMETER_AUTHORIZATION].sudo().search([("parameter_id", "=", way.parameter_id.id)]).person_id
        )
        if not people.filtered(lambda person: person.department_id == way.department_id):
            reasons.append(
                (
                    REASON_CANNOT_PERFORM_YET,
                    self.env._("Nobody of %s is authorized to test its parameter.", way.department_id.display_name),
                )
            )
        has_machine = self.env[MODEL_MACHINE_METHOD].sudo().search_count([("method_id", "=", way.method_id.id)])
        if not has_machine and not way.duration_minutes:
            reasons.append((REASON_CANNOT_PERFORM_YET, self.env._("It needs no machine and has no duration yet.")))
        return reasons
