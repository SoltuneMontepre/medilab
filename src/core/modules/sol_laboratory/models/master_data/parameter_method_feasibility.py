from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.feasibility import (
    CAUSE_NO_DURATION,
    CAUSE_NO_USABLE_MACHINE,
    CAUSE_NOBODY_AUTHORIZED,
    CAUSE_NOT_APPLICABLE,
    CAUSE_SUBCONTRACTOR,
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
        """Why the way cannot be tested now on the sample type, as (reason group, cause, message) triples, the first
        that applies first; empty when it can."""
        self.ensure_one()
        way = self.sudo()
        reasons = []
        if sample_type is not None and not way._applicability(sample_type):
            reasons.append(
                (REASON_CANNOT_PERFORM_YET, CAUSE_NOT_APPLICABLE, self.env._("It does not apply to the sample type."))
            )
        message = way._unavailable_reason()
        if message:
            if way.subcontractor_id:
                reasons.append((REASON_SUBCONTRACTOR_UNAVAILABLE, CAUSE_SUBCONTRACTOR, message))
            else:
                reasons.append((REASON_NO_EQUIPMENT, CAUSE_NO_USABLE_MACHINE, message))
        reasons += [(REASON_CANNOT_PERFORM_YET, cause, message) for cause, message in way._setup_gaps()]
        return reasons

    def _setup_gaps(self):
        """What the in-house way's setup lacks for a test of it to be placed, as (cause, message) pairs: a person of its
        department authorized for its parameter, and a duration when no machine runs its method. Empty for a
        subcontracted way."""
        self.ensure_one()
        way = self.sudo()
        if way.subcontractor_id:
            return []
        gaps = []
        people = (
            self.env[MODEL_PARAMETER_AUTHORIZATION]
            .sudo()
            .search([("parameter_id", "=", way.parameter_id.id)])
            .person_id
        )
        if not people.filtered(lambda person: person.department_id == way.department_id):
            gaps.append(
                (
                    CAUSE_NOBODY_AUTHORIZED,
                    self.env._("Nobody of %s is authorized to test its parameter.", way.department_id.display_name),
                )
            )
        has_machine = self.env[MODEL_MACHINE_METHOD].sudo().search_count([("method_id", "=", way.method_id.id)])
        if not has_machine and not way.duration_minutes:
            gaps.append(
                (
                    CAUSE_NO_DURATION,
                    self.env._(
                        "%s has not set how long it takes, and no machine runs its method, so it cannot be scheduled.",
                        way.department_id.display_name,
                    ),
                )
            )
        return gaps

    def _blocked_reason(self, sample_type):
        """A way whose setup lacks what a test of it needs to be placed is not offered either, since an order of it
        could never be scheduled. Staff are told what it lacks and which department completes it; a customer is not
        told the laboratory's setup."""
        reason = super()._blocked_reason(sample_type)
        if reason:
            return reason
        gaps = self._setup_gaps()
        if not gaps:
            return False
        if self.env.user.share:
            return self.env._("It cannot be tested now.")
        return gaps[0][1]
