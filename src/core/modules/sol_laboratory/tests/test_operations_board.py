from datetime import timedelta

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged

from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_LOCATION, MODEL_OPERATIONS_BOARD


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestOperationsBoard(ResultCase):
    """The tester's lead test is booked on AAS 1, which stands in a room of the department."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        room = cls.env[MODEL_LOCATION].create(
            {"code": "LAB-1", "name": "Chemistry room", "department_id": cls.department.id}
        )
        cls.fast.location_id = room
        cls.room = room

    def setUp(self):
        super().setUp()
        self.booking = self.schedule(self.test, self.tester)

    def board(self, person) -> dict:
        return self.env[MODEL_OPERATIONS_BOARD].with_user(person.user_id).get_board_data()

    def test_a_tester_sees_their_own_bookings_and_tests(self):
        data = self.board(self.tester)

        self.assertEqual(data["scope"], "personal")
        row = next(row for row in data["bookings"] if row["id"] == self.booking.id)
        self.assertTrue(row["own"])
        self.assertEqual(row["code"], self.sample.code)
        self.assertIn(self.test.id, [test["id"] for test in data["tests"]])
        self.assertIn(self.fast.id, [machine["id"] for machine in data["machines"]])
        self.assertNotIn("departments", data)

    def test_another_tester_sees_only_that_the_machine_is_taken(self):
        data = self.board(self.other_tester)

        self.assertEqual(data["scope"], "personal")
        self.assertFalse([row for row in data["bookings"] if row["id"] == self.booking.id])
        row = next(row for row in data["timeline"] if row["id"] == self.booking.id)
        self.assertFalse(row["own"])
        self.assertEqual(row["machine_id"], self.fast.id)
        self.assertFalse({"code", "parameter", "person", "test_id"} & row.keys())
        self.assertNotIn(self.test.id, [test["id"] for test in data["tests"]])

    def test_the_head_of_department_sees_the_department(self):
        data = self.board(self.head)

        self.assertEqual(data["scope"], "department")
        row = next(row for row in data["bookings"] if row["id"] == self.booking.id)
        self.assertEqual(row["person"], self.tester.name)
        self.assertIn(self.department.name, [department["name"] for department in data["departments"]])

    def test_a_test_whose_booking_missed_its_start_says_so(self):
        def row():
            return next(test for test in self.board(self.tester)["tests"] if test["id"] == self.test.id)

        self.assertFalse(row()["missed"])
        with freeze_time(self.booking.starts_at + timedelta(minutes=5)):
            self.env.invalidate_all()
            self.assertTrue(row()["missed"])

    def test_a_machine_in_maintenance_counts_as_down_for_its_department(self):
        self.slow.location_id = self.fast.location_id
        self.slow.service_ids = [
            Command.create(
                {"kind": "maintenance", "downtime_start": MONDAY, "downtime_end": MONDAY + timedelta(hours=3)}
            )
        ]

        department = next(row for row in self.board(self.head)["departments"] if row["name"] == self.department.name)

        self.assertEqual((department["unavailable_machines"], department["machine_count"]), (1, 2))

    def test_only_a_test_whose_task_waits_for_a_tester_is_unassigned_work(self):
        waiting, queued = self.new_test(), self.new_test()
        (waiting | queued).sample_id.request_id.write({"status": "confirmed"})
        self.testing_task(queued)

        department = next(row for row in self.board(self.head)["departments"] if row["name"] == self.department.name)

        self.assertEqual(department["unassigned_tests"], 1)

    def test_a_person_outside_the_laboratory_has_no_board(self):
        outsider = self.create_person("Tran Van Giang", login="giang.tran")

        self.assertEqual(self.board(outsider), {"scope": False})
