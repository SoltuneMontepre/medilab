from datetime import UTC, datetime, timedelta

from odoo.fields import Command
from odoo.tests import tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from .result_case import ResultCase
from .scheduling_case import calibrated
from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CALENDAR_EVENT,
    MODEL_LOCATION,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_ids

GENERAL_TASK_TYPE = "sol_laboratory.task_type_general"


@tagged("post_install", "-at_install")
class TestMedilabMobileCalendar(ResultCase, PhoneCalls):
    """Personal calendar on Medilab Mobile: returns only active calendar.event records the person attends in the
    requested window, with their kind and related document."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for person in (cls.tester, cls.other_tester, cls.head):
            person.user_id.password = PASSWORD

    def test_calendar_lists_only_active_events_the_person_attends_with_kinds_and_documents(self):
        base = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
        naive_base = base.replace(tzinfo=None)
        tester_partner_ids = persisted_ids(self.tester.user_id.partner_id)
        other_partner_ids = persisted_ids(self.other_tester.user_id.partner_id)

        task = self.env[MODEL_TASK].create(
            {
                "type_id": self.env.ref(GENERAL_TASK_TYPE).id,
                "name": "Prepare calibration standards",
                "assignee_id": self.tester.id,
                "department_id": self.department.id,
                "planned_start": naive_base,
                "planned_end": naive_base + timedelta(hours=1),
                "deadline": naive_base + timedelta(hours=4),
            }
        )
        room = self.env[MODEL_LOCATION].create({"name": "Meeting Room A", "code": "ROOM-CAL-A", "is_bookable": True})
        room_event = (
            self.env[MODEL_CALENDAR_EVENT]
            .with_user(self.head.user_id)
            .create(
                {
                    "name": "Quality review",
                    "start": naive_base + timedelta(hours=2),
                    "stop": naive_base + timedelta(hours=3),
                    "location_id": room.id,
                    "partner_ids": [Command.set(tester_partner_ids)],
                }
            )
        )
        machine = self.env[MODEL_MACHINE].create(calibrated({"name": "AAS-01", "code": "AAS-CAL-01"}))
        booking = self.env[MODEL_MACHINE_BOOKING].create(
            {
                "machine_id": machine.id,
                "sample_test_id": self.test.id,
                "person_id": self.tester.id,
                "starts_at": naive_base + timedelta(hours=4),
                "ends_at": naive_base + timedelta(hours=5),
                "status": "scheduled",
            }
        )
        plain_event = self.env[MODEL_CALENDAR_EVENT].create(
            {
                "name": "Safety briefing",
                "start": naive_base + timedelta(hours=6),
                "stop": naive_base + timedelta(hours=7),
                "partner_ids": [Command.set(tester_partner_ids)],
            }
        )
        # Another person's event and an archived event must not appear.
        self.env[MODEL_CALENDAR_EVENT].create(
            {
                "name": "Other tester's task",
                "start": naive_base + timedelta(hours=1),
                "stop": naive_base + timedelta(hours=2),
                "partner_ids": [Command.set(other_partner_ids)],
            }
        )
        self.env[MODEL_CALENDAR_EVENT].create(
            {
                "name": "Cancelled meeting",
                "start": naive_base + timedelta(hours=1),
                "stop": naive_base + timedelta(hours=2),
                "active": False,
                "partner_ids": [Command.set(tester_partner_ids)],
            }
        )

        start_param = base.isoformat().replace("+00:00", "Z")
        end_param = (base + timedelta(days=1)).isoformat().replace("+00:00", "Z")
        calendar = self.answered(
            self.on_phone(self.tester, "GET", f"/calendar?start={start_param}&end={end_param}")
        )
        doc = self.answered(self.on_phone(self.tester, "GET", f"/documents/calendar.event/{room_event.id}"))

        events = calendar["events"]
        self.assertEqual(
            [item["name"] for item in events],
            [
                "Prepare calibration standards",
                "Quality review",
                f"AAS-01: {booking.display_name}",
                "Safety briefing",
            ],
        )
        self.assertEqual([item["kind"] for item in events], ["task", "location_booking", "machine_booking", "event"])
        self.assertEqual(events[0]["document"], {
            "model": MODEL_TASK,
            "id": task.id,
            "code": "",
            "screen": "task",
        })
        self.assertIsNone(events[1]["document"])
        self.assertEqual(events[1]["location"], room.display_name)
        self.assertEqual(events[2]["document"], {
            "model": self.test._name,
            "id": self.test.id,
            "code": self.sample.code,
            "screen": "sample_test",
        })
        self.assertEqual(events[3]["id"], plain_event.id)
        self.assertIsNone(events[3]["document"])
        self.assertEqual(doc["screen"], "calendar_event")

    def test_calendar_refuses_inverted_overlong_or_invalid_ranges(self):
        self.assertApiRefused(
            INVALID_REQUEST,
            self.on_phone(self.tester, "GET", "/calendar?start=not-a-date&end=2026-12-11T00:00:00Z"),
        )
        self.assertApiRefused(
            INVALID_REQUEST,
            self.on_phone(self.tester, "GET", "/calendar?start=2026-12-11T00:00:00Z&end=2026-12-10T00:00:00Z"),
        )
        self.assertApiRefused(
            INVALID_REQUEST,
            self.on_phone(self.tester, "GET", "/calendar?start=2026-12-01T00:00:00Z&end=2027-01-05T00:00:00Z"),
        )
