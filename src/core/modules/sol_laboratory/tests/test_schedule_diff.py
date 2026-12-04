from datetime import timedelta

from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .plan_revision_case import AFTERNOON, TUESDAY, WEDNESDAY, PlanRevisionCase


@freeze_time(TUESDAY)
@tagged("post_install", "-at_install")
class TestScheduleDiff(PlanRevisionCase):
    """Urgent X arrives; the revision holds back Z and Y, whose moves would pass their due date."""

    def diff(self, person):
        return self.open_revision().with_user(person.user_id).get_schedule_diff()

    def test_held_back_moves_are_at_risk_and_shift_nothing(self):
        self.urgent_arrives()

        diff = self.diff(self.head)

        summary = diff["summary"]
        self.assertEqual((summary["held_back"], summary["at_risk"], summary["shifted"]), (2, 2, 0))
        self.assertEqual({move["consequence"] for move in diff["moves"]}, {"risk"})
        self.assertEqual({move["old_start"] for move in diff["moves"]}, {str(WEDNESDAY), str(AFTERNOON)})
        self.assertEqual([machine["id"] for machine in diff["machines"]], self.fast.ids)
        self.assertIn("off_hours", {band["kind"] for band in diff["bands"]})

    def test_a_booking_of_another_department_shows_only_that_the_machine_is_taken(self):
        self.microbiologist.tz = "UTC"
        m = self.booked(self.committed(self.microbiology_way), self.microbiologist)
        m._set(
            {
                "machine_id": self.fast.id,
                "starts_at": AFTERNOON + timedelta(hours=4),
                "ends_at": AFTERNOON + timedelta(hours=5),
            }
        )
        self.urgent_arrives()

        other = next(row for row in self.diff(self.head)["others"] if row["id"] == m.id)

        self.assertFalse(other["readable"])
        self.assertFalse({"code", "parameter", "person"} & other.keys())

    def test_a_tester_who_may_not_read_revisions_gets_no_diff(self):
        self.urgent_arrives()

        with self.assertRaises(AccessError):
            self.diff(self.tester)
