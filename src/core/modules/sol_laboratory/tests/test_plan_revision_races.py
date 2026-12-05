from datetime import timedelta

from odoo.tests import tagged
from odoo.tools import SQL

from .cross_department_race_case import CrossDepartmentRaceCase
from .plan_proposals import PlanProposesOnly
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_MACHINE_BOOKING, MODEL_PLAN_REVISION

REVISION_PERMISSIONS = ("plan_revision_read_all", "plan_revision_move_read_all")


@tagged("post_install", "-at_install")
class TestPlanRevisionRaces(PlanProposesOnly, CrossDepartmentRaceCase):
    """A revision moves the shared tester's scheduled booking of each department a day later; each department's head
    approves the move of their department at the same time as the other."""

    def setUp(self):
        super().setUp()
        self.committed(self.propose_revision)
        self.addCleanup(self.committed, self.remove_revision)

    def propose_revision(self, env):
        self.grant(env, 1, REVISION_PERMISSIONS)
        bookings = env[MODEL_MACHINE_BOOKING].sudo()
        first = self.booking_of(env, 0)
        first.with_user(self.user_ids[1]).action_approve()
        bookings._plan(env[MODEL_DEPARTMENT].browse(self.second_department_id))
        second = self.booking_of(env, 2)
        second.with_user(self.user_ids[2]).action_approve()
        leaving = first | second
        later = max(first.ends_at, second.ends_at) + timedelta(days=1)
        planned, moves = bookings.browse(), []
        for booking in (first, second):
            way = booking.sample_test_id.parameter_method_id
            length = booking.ends_at - booking.starts_at
            start = bookings._free_slot(
                booking.machine_id,
                length,
                booking.person_id,
                later + timedelta(days=30),
                later,
                leaving,
                rooms=bookings._room_steps(way),
                way=way,
                sample=booking.sample_test_id.sample_id,
                planned=planned,
            )
            self.assertTrue(start, "Precondition: a later slot is free")
            planned |= bookings.new(
                booking._simulation_values(booking.machine_id, booking.method_id, start, start + length)
            )
            moves.append(
                {
                    "booking_id": booking.id,
                    "department_id": booking.department_id.id,
                    "machine_id": booking.machine_id.id,
                    "previous_starts_at": booking.starts_at,
                    "previous_ends_at": booking.ends_at,
                    "starts_at": start,
                    "ends_at": start + length,
                    "status": "proposed",
                }
            )
        revision = env[MODEL_PLAN_REVISION].create(
            {
                "department_id": self.department_id,
                "reason": "Moves both bookings of the shared tester a day later",
                "move_ids": [(0, 0, values) for values in moves],
            }
        )
        self.revision_id = revision.id
        self.new_starts = {values["booking_id"]: values["starts_at"] for values in moves}

    def remove_revision(self, env):
        env.cr.execute(SQL("DELETE FROM medilab_plan_revision_move WHERE revision_id = %s", self.revision_id))
        env.cr.execute(SQL("DELETE FROM medilab_plan_revision WHERE id = %s", self.revision_id))

    def approving(self, number):
        def action(env):
            env[MODEL_PLAN_REVISION].browse(self.revision_id).with_user(self.user_ids[number]).action_approve()

        return action

    def revision_state(self, env):
        revision = env[MODEL_PLAN_REVISION].browse(self.revision_id)
        return {
            "status": revision.status,
            "moves": sorted(revision.move_ids.mapped("status")),
            "starts": {move.booking_id.id: move.booking_id.starts_at for move in revision.move_ids},
        }

    def test_the_last_two_approvals_apply_the_revision_once(self):
        revision_id = self.revision_id

        # Each approval has read the revision, with the other's move still proposed, when it decides.
        self.race(
            self.approving(1),
            self.approving(2),
            MODEL_PLAN_REVISION,
            "_lock",
            lambda revisions, _args: revisions.ids == [revision_id],
        )

        state = self.committed(self.revision_state)
        self.assertEqual(state["status"], "applied", (state, self.race_evidence))
        self.assertEqual(state["moves"], ["applied", "applied"], (state, self.race_evidence))
        self.assertEqual(state["starts"], self.new_starts, (state, self.race_evidence))
        self.assertFalse(self.committed(self.tester_overlaps), self.race_evidence)
