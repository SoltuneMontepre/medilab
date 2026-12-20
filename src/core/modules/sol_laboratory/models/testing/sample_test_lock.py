from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.catalog import LOCKING_KINDS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_MACHINE_BOOKING,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestLockBase
else:
    SampleTestLockBase = object

# Fields only the accreditation check and the Lab Head's unlock write.
LOCK_FIELDS = frozenset(
    {
        "outside_accreditation",
        "accreditation_unlocked_by_id",
        "accreditation_unlocked_at",
        "accreditation_unlock_reason",
        "lapsed_certificate_id",
    }
)


# Chỉ Tiêu Của Mẫu: an in-house test outside the accreditation scope is locked until the Lab Head unlocks it.
class SampleTestLock(models.Model, SampleTestLockBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # True while the laboratory has recorded an accreditation certificate, the test's way of testing, or its sample
        # type's default way before one is chosen, is in-house and no line of an active certificate valid that day
        # covers its method, parameter and sample type. Approving or cancelling the test keeps the value it had then.
        outside_accreditation = fields.Boolean(readonly=True, copy=False, index=True)
        # The Lab Head who let the test go ahead outside the accreditation scope; empty until then.
        accreditation_unlocked_by_id = fields.Many2one(
            MODEL_PERSON, string="Unlocked By", readonly=True, copy=False, ondelete="restrict"
        )
        # When the Lab Head unlocked the test.
        accreditation_unlocked_at = fields.Datetime(string="Unlocked At", readonly=True, copy=False)
        # Why the Lab Head let the test go ahead outside the accreditation scope.
        accreditation_unlock_reason = fields.Text(string="Unlock Reason", readonly=True, copy=False)
        # True while the test is outside the accreditation scope, still open and not unlocked: it is not planned or
        # booked and takes no result.
        accreditation_locked = fields.Boolean(
            string="Locked", compute="_compute_accreditation_locked", store=True, index=True
        )
        # The certificate whose renewal is pending that alone covers the open test, which therefore is not locked; a
        # result entered meanwhile records it and its report is held. Empty once a valid certificate covers the test.
        lapsed_certificate_id = fields.Many2one(
            MODEL_ACCREDITATION_CERTIFICATE,
            string="Lapsed Certificate",
            readonly=True,
            copy=False,
            index="btree_not_null",
        )
        # True when the current person may unlock the test: it is locked and they are the Lab Head.
        can_unlock_accreditation = fields.Boolean(compute="_compute_can_unlock_accreditation")

    @api.depends("outside_accreditation", "accreditation_unlocked_at", "status")
    def _compute_accreditation_locked(self):
        finished = self._finished_statuses()
        for test in self:
            test.accreditation_locked = (
                test.outside_accreditation and not test.accreditation_unlocked_at and test.status not in finished
            )

    @api.depends_context("uid")
    @api.depends("accreditation_locked")
    def _compute_can_unlock_accreditation(self):
        lab_head = self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
        for test in self:
            test.can_unlock_accreditation = lab_head and test.accreditation_locked

    def write(self, vals):
        if LOCK_FIELDS & set(vals) and not self.env.su:
            raise UserError(self.env._("A test is unlocked outside the accreditation scope only by the Lab Head."))
        return super().write(vals)

    def _refresh_accreditation(self):
        super()._refresh_accreditation()
        self._refresh_outside_accreditation()

    @api.model
    def _refresh_accreditation_of_methods(self, methods):
        super()._refresh_accreditation_of_methods(methods)
        # Tests without a chosen way follow their sample type's default way, which may use the methods.
        self.sudo().search(
            [
                ("parameter_method_id", "=", False),
                ("parameter_id.method_ids.method_id", "in", methods.ids),
                ("status", "not in", self._finished_statuses()),
            ]
        )._refresh_outside_accreditation()

    @api.model
    def _refresh_open_tests(self):
        self.sudo().search([("status", "not in", self._finished_statuses())])._refresh_accreditation()

    def _refresh_outside_accreditation(self):
        """Work out again whether the open tests are outside the accreditation scope, and take the tests this locks out
        of their departments' plans; finished tests keep the value they had."""
        tests = self.sudo().filtered(lambda test: test.status not in self._finished_statuses())
        keys = {}
        accredited_laboratory = self.env[MODEL_ACCREDITATION_CERTIFICATE]._laboratory_has_certificate()
        for test in tests if accredited_laboratory else ():
            way = test.way_id
            if way and not way.subcontractor_id:
                keys[test] = (way.method_id.id, test.parameter_id.id, test.sample_id.sample_type_id.id)
        scope_lines = self.env[MODEL_ACCREDITATION_SCOPE_LINE]
        covered = scope_lines._covered(set(keys.values()), kinds=LOCKING_KINDS)
        lapsed = scope_lines._covering_certificates({key for key in keys.values() if key not in covered}, lapsed=True)
        locked_before = tests.filtered("accreditation_locked")
        changes = {}
        for test in tests:
            key = keys.get(test)
            lapsed_certificate = lapsed[key][:1] if key in lapsed else test.lapsed_certificate_id.browse()
            outside = key is not None and key not in covered and not lapsed_certificate
            if test.outside_accreditation != outside or test.lapsed_certificate_id != lapsed_certificate:
                changes.setdefault((outside, lapsed_certificate.id), []).append(test.id)
        for (outside, lapsed_certificate_id), test_ids in changes.items():
            tests.browse(test_ids).write(
                {"outside_accreditation": outside, "lapsed_certificate_id": lapsed_certificate_id}
            )
        (tests.filtered("accreditation_locked") - locked_before)._leave_plan_when_locked()

    def _ways_in_scope(self, ways):
        """The ways of testing among ``ways`` that keep the test inside the accreditation scope, for the plan to choose
        from: all of them when the laboratory has no certificate, the Lab Head unlocked the test, or none keeps it."""
        self.ensure_one()
        test = self.sudo()
        if not ways or test.accreditation_unlocked_at:
            return ways
        if not self.env[MODEL_ACCREDITATION_CERTIFICATE]._laboratory_has_certificate():
            return ways
        sample_type = test.sample_id.sample_type_id
        keys = {way: (way.method_id.id, test.parameter_id.id, sample_type.id) for way in ways}
        scope_lines = self.env[MODEL_ACCREDITATION_SCOPE_LINE]
        covered = scope_lines._covered(set(keys.values()), kinds=LOCKING_KINDS)
        lapsed = scope_lines._covering_certificates({key for key in keys.values() if key not in covered}, lapsed=True)
        kept = ways.filtered(lambda way: bool(way.subcontractor_id) or keys[way] in covered or keys[way] in lapsed)
        return kept or ways

    def _leave_plan_when_locked(self):
        """Return the scheduled bookings of the tests that became locked to their plans, and recalculate the plans
        that propose them a slot; a measurement already started keeps its place."""
        if not self:
            return
        bookings = self.sudo().booking_ids
        scheduled = bookings.filtered(lambda booking: booking.status == "scheduled")
        scheduled._return_to_plan(
            lambda env: env._("Its test is outside the accreditation scope and waits for the Lab Head to unlock it.")
        )
        proposed = bookings.filtered(lambda booking: booking.status == "proposed")
        if proposed:
            proposed._plan(proposed.department_id)

    def _booking_refusal(self):
        refusal = super()._booking_refusal()
        if refusal or not self.sudo().accreditation_locked:
            return refusal
        return self._locked_message()

    def _result_refusal(self):
        refusal = super()._result_refusal()
        if refusal or not self.sudo().accreditation_locked:
            return refusal
        return self._locked_message()

    def _locked_message(self):
        self.ensure_one()
        test = self.sudo()
        return self.env._(
            "%(test)s is outside the accreditation scope: no valid certificate covers %(method)s for %(parameter)s on "
            "%(sample_type)s. It waits for the Lab Head to unlock it.",
            test=test.display_name,
            method=test.way_id.method_id.code or "",
            parameter=test.parameter_id.display_name,
            sample_type=test.sample_id.sample_type_id.display_name,
        )

    def action_unlock_accreditation(self, reason):
        """Let the locked tests go ahead outside the accreditation scope, with the Lab Head's reason, and plan them."""
        if not self.env[MODEL_MACHINE_BOOKING]._is_lab_head():
            raise UserError(self.env._("Only the Lab Head unlocks a test outside the accreditation scope."))
        reason = (reason or "").strip()
        if not reason:
            raise UserError(self.env._("Give the reason for testing outside the accreditation scope."))
        tests = self.sudo()
        not_locked = tests.filtered(lambda test: not test.accreditation_locked)
        if not_locked:
            raise UserError(
                self.env._(
                    "Only locked tests are unlocked; these are not: %s",
                    ", ".join(str(test.display_name) for test in not_locked),
                )
            )
        tests.write(
            {
                "accreditation_unlocked_by_id": self.env[MODEL_PERSON]._current().id,
                "accreditation_unlocked_at": fields.Datetime.now(),
                "accreditation_unlock_reason": reason,
            }
        )
        departments = tests.mapped(lambda test: test._testing_task().department_id)
        if departments:
            self.env[MODEL_MACHINE_BOOKING].sudo()._plan(departments)
        return True
