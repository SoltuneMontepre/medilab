from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestEligibilityBase
else:
    SampleTestEligibilityBase = object


# Chỉ Tiêu Của Mẫu: whether a sample test can be booked.
class SampleTestEligibility(models.Model, SampleTestEligibilityBase):
    _inherit = MODEL_SAMPLE_TEST

    def _booking_refusal(self):
        """Why the test cannot be booked now; empty when it can. Its sample must be received by the department testing
        it and not be on hold, and the test must not be cancelled."""
        self.ensure_one()
        test = self.sudo()
        if test.status == "cancelled":
            return self.env._("%s is cancelled.", test.display_name)
        if test.sample_id.status == "on_hold":
            return self.env._("%s waits for more sample: its sample is on hold.", test.display_name)
        department = test._tested_by()
        received = department and self.env[MODEL_SAMPLE_HANDOVER].sudo().search_count(
            Domain("sample_id", "=", test.sample_id.id)
            & Domain("department_id", "=", department.id)
            & Domain("received_at", "!=", False),
            limit=1,
        )
        if not received:
            return self.env._("%s waits until its department receives its sample.", test.display_name)
        return ""

    def _check_bookable(self):
        for test in self:
            refusal = test._booking_refusal()
            if refusal:
                raise UserError(refusal)

    def action_approve_booking(self):
        self._check_bookable()
        for test in self:
            assignee = test._testing_task().assignee_id
            if assignee:
                self.env[MODEL_PARAMETER_AUTHORIZATION]._check_authorized(assignee, test.parameter_id)
        return super().action_approve_booking()

    @api.depends_context("uid")
    def _compute_recommendation(self):
        """Only a bookable test is recommended a slot, and only to whom may take or adjust its testing task: its
        assignee authorized for its parameter; while the task waits in its department's queue, a person of the
        department authorized for it; and whoever reads the department's bookings, such as its head."""
        reader = self._slot_reader()
        shown = self.filtered(lambda test: test.sudo()._shows_slot_to(*reader))
        result = super(SampleTestEligibility, shown)._compute_recommendation()
        (self - shown).update(
            {
                "recommended_method_id": False,
                "recommended_machine_id": False,
                "recommended_start": False,
                "recommended_end": False,
                "recommended_run_size": 0,
                "recommended_previous_start": False,
            }
        )
        return result

    @api.model
    def _slot_reader(self):
        """Who reads proposed slots: the current person, and the domain of the bookings they read, None when they read
        every booking."""
        if self.env.su:
            return self.env[MODEL_PERSON], None
        bookings = self.env[MODEL_MACHINE_BOOKING]
        domain = None if "all" in bookings._user_scopes("read") else bookings._permission_domain("read")
        return self.env[MODEL_PERSON]._current(), domain

    def _shows_slot_to(self, person, readable):
        """True when the test's proposed slot shows to the person who reads the bookings of the readable domain."""
        self.ensure_one()
        if self._booking_refusal():
            return False
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION]
        task = self._testing_task()
        assignee = task.assignee_id
        if assignee and not authorizations._authorized(assignee, self.parameter_id):
            return False
        if readable is None or (person and assignee == person):
            return True
        if (
            not assignee
            and person
            and person.department_id == task.department_id
            and authorizations._authorized(person, self.parameter_id)
        ):
            return True
        proposal = self._proposed_booking()
        return bool(proposal) and bool(
            self.env[MODEL_MACHINE_BOOKING].sudo().search_count(Domain("id", "=", proposal.id) & readable)
        )
