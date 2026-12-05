from datetime import timedelta

from odoo.tests import tagged
from odoo.tools import SQL

from .cross_department_race_case import CrossDepartmentRaceCase
from .plan_proposals import PlanProposesOnly
from odoo.addons.sol_laboratory.constants.models import MODEL_PLAN_REVISION

REVISION_PERMISSIONS = ("plan_revision_read_all", "plan_revision_move_read_all")


@tagged("post_install", "-at_install")
class TestTesterReservationRaces(PlanProposesOnly, CrossDepartmentRaceCase):
    """Each department's plan proposes the shared tester at the same time on its own machine; the two heads reserve
    them at once."""

    def proposals_overlap(self, env):
        first, second = self.booking_of(env, 0), self.booking_of(env, 2)
        return (
            (first.status, second.status),
            (first.person_id.id, second.person_id.id),
            first.machine_id != second.machine_id,
            first.starts_at < second.ends_at and second.starts_at < first.ends_at,
        )

    def assert_one_reservation(self, outcomes):
        committed = [name for name, (state, _result) in outcomes.items() if state == "committed"]
        self.assertEqual(len(committed), 1, self.race_evidence)
        self.assertFalse(self.committed(self.tester_overlaps), self.race_evidence)
        self.committed(self.assert_committed_invariants)

    def test_two_departments_cannot_reserve_one_tester_at_the_same_time(self):
        tester = self.person_ids[0]
        self.assertEqual(
            self.committed(self.proposals_overlap), (("proposed", "proposed"), (tester, tester), True, True)
        )

        outcomes = self.race(
            self.approve(0, 1),
            self.approve(2, 2),
            boundaries={"first": self.queueing(0), "second": self.queueing(2)},
        )

        self.assert_one_reservation(outcomes)

    def test_a_revision_and_an_approval_cannot_reserve_one_tester_at_the_same_time(self):
        def move_back_by_revision(env):
            # The first department's booking is scheduled an hour later; its revision moves it back to the slot the
            # second department proposes for the same tester.
            self.grant(env, 1, REVISION_PERMISSIONS)
            first = self.booking_of(env, 0)
            first.with_user(self.user_ids[1]).action_approve()
            start, end = first.starts_at, first.ends_at
            first._set({"starts_at": start + timedelta(hours=1), "ends_at": end + timedelta(hours=1)})
            revision = env[MODEL_PLAN_REVISION].create(
                {
                    "department_id": self.department_id,
                    "reason": "Moves the booking back",
                    "move_ids": [
                        (
                            0,
                            0,
                            {
                                "booking_id": first.id,
                                "department_id": first.department_id.id,
                                "machine_id": first.machine_id.id,
                                "previous_starts_at": first.starts_at,
                                "previous_ends_at": first.ends_at,
                                "starts_at": start,
                                "ends_at": end,
                            },
                        )
                    ],
                }
            )
            return revision.id

        revision_id = self.committed(move_back_by_revision)
        self.addCleanup(
            self.committed,
            lambda env: env.cr.execute(SQL("DELETE FROM medilab_plan_revision WHERE id = %s", revision_id)),
        )

        def approve_revision(env):
            env[MODEL_PLAN_REVISION].browse(revision_id).with_user(self.user_ids[1]).action_approve()

        outcomes = self.race(
            approve_revision,
            self.approve(2, 2),
            boundaries={
                "first": (MODEL_PLAN_REVISION, "_lock", lambda revisions, _args: revisions.ids == [revision_id]),
                "second": self.queueing(2),
            },
        )

        # The approval that loses the race either fails or, for the revision, replaces it with the recalculation.
        applied = self.committed(lambda env: env[MODEL_PLAN_REVISION].browse(revision_id).status == "applied")
        self.assertEqual(outcomes["second"][0] == "committed", not applied, self.race_evidence)
        self.assertFalse(self.committed(self.tester_overlaps), self.race_evidence)
        self.committed(self.assert_committed_invariants)
