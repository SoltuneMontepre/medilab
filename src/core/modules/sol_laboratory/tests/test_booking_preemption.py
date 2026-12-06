from datetime import date
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .plan_revision_case import RUN, THURSDAY, TUESDAY, WEDNESDAY, PlanRevisionCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_COMMITTED_DATE_CHANGE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_PREEMPT,
    MODEL_PLANNING_BOARD,
    MODEL_TEST_REQUEST,
)

PREEMPTED_EVENT = "sol_laboratory.event_machine_booking_preempted"
REASON = "The customer's recall cannot wait."
SALES_PERMISSIONS = ("sample_test.read.all", "test_request.read.all")


@freeze_time(TUESDAY)
@tagged("post_install", "-at_install")
class TestBookingPreemption(PlanRevisionCase):
    """Urgent X arrives with no slot left before its due date: Z holds Wednesday morning and Y the afternoon on GC-01.
    The Lab Head preempts Z for X."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lab_head = cls.create_person(
            "Tran Thi Lan",
            login="lan.tran",
            permissions=(
                "sample_test.read.all",
                "machine_booking.read.all",
                "machine_booking.create.all",
                "machine_booking.edit.all",
            ),
        )
        cls.sales = cls.create_person("Vo Thi Sales", login="sales.vo", permissions=SALES_PERMISSIONS)

    def setUp(self):
        super().setUp()
        self.x_test, self.x = self.urgent_arrives()
        self.assertFalse(self.x.starts_at, "Precondition: X has no slot before its due date")

    def wizard(self, person=None, **values):
        return (
            self.env[MODEL_MACHINE_BOOKING_PREEMPT]
            .with_user((person or self.lab_head).user_id)
            .create({"booking_id": self.z.id, "priority_test_id": self.x_test.id, "reason": REASON, **values})
        )

    def preempt(self):
        self.wizard().action_confirm()

    def notified(self, record):
        messages = self.env["mail.message"].search(
            [
                ("model", "=", record._name),
                ("res_id", "=", record.id),
                ("subtype_id", "=", self.env.ref(PREEMPTED_EVENT).id),
            ]
        )
        return messages.notification_ids.res_partner_id

    def sales_read(self):
        request = (
            self.env[MODEL_TEST_REQUEST].with_user(self.sales.user_id).browse(self.z_test.sample_id.request_id.ids)
        )
        request.invalidate_recordset(["preempted_test_count", "preempted_earliest_date"])
        return request.read(["preempted_test_count", "preempted_earliest_date"])[0]

    def test_only_the_lab_head_preempts(self):
        for person in (self.head, self.tester):
            self.assertFalse(self.z.with_user(person.user_id).can_preempt)
        for person in (self.head, self.tester, self.sales):
            with self.subTest(person=person.name):
                with self.assertRaises(AccessError):
                    self.z.with_user(person.user_id).action_preempt()
                with self.assertRaises(AccessError):
                    self.wizard(person)
                with self.assertRaises(AccessError):
                    self.z.with_user(person.user_id)._preempt(REASON, self.x_test)
        self.assertTrue(self.z.with_user(self.lab_head.user_id).can_preempt)
        self.assertEqual(
            self.z.with_user(self.lab_head.user_id).action_preempt()["res_model"], MODEL_MACHINE_BOOKING_PREEMPT
        )
        self.assertEqual(self.z.status, "scheduled")

    def test_the_board_offers_preempting_only_to_the_lab_head(self):
        board = self.env[MODEL_PLANNING_BOARD]
        department = self.department.id
        self.assertTrue(board.with_user(self.lab_head.user_id).get_planning_data(department)["can_preempt"])
        self.assertFalse(board.with_user(self.head.user_id).get_planning_data(department)["can_preempt"])

    def test_a_preemption_without_a_reason_is_refused(self):
        wizard = self.wizard(reason="   ")

        with self.assertRaisesRegex(UserError, "Give a reason"):
            wizard.action_confirm()

        self.assertEqual(self.z.status, "scheduled")

    def test_only_a_scheduled_booking_that_has_not_started_is_preempted(self):
        for status in ("in_progress", "done", "proposed", "cancelled"):
            with self.subTest(status=status):
                self.z._set({"status": status})
                with self.assertRaisesRegex(UserError, "Only a scheduled booking"):
                    self.wizard().action_confirm()

    def test_a_booking_of_equal_or_higher_priority_is_not_preempted(self):
        with self.assertRaisesRegex(UserError, "not of a lower priority"):
            self.wizard(priority_test_id=self.y_test.id).action_confirm()
        self.z_test.with_user(self.tester.user_id)._mark_urgent("Another recall")
        with self.assertRaisesRegex(UserError, "not of a lower priority"):
            self.preempt()

        self.assertEqual(self.z.status, "scheduled")

    def test_the_dialog_offers_lower_priority_bookings_and_higher_priority_tests(self):
        wizard = self.wizard()

        self.assertLessEqual(self.z | self.y, wizard.allowed_booking_ids)
        self.assertNotIn(self.x, wizard.allowed_booking_ids)
        self.assertIn(self.x_test, wizard.allowed_test_ids)
        self.assertNotIn(self.y_test, wizard.allowed_test_ids)

    def test_the_dialog_shows_the_bookings_to_preempt_on_their_machine(self):
        dialog = self.env[MODEL_MACHINE_BOOKING_PREEMPT]
        with self.assertRaises(AccessError):
            dialog.with_user(self.head.user_id).get_preview(False, self.x_test.id)
        dialog = dialog.with_user(self.lab_head.user_id)

        preview = dialog.get_preview(False, self.x_test.id)

        lane = next(lane for lane in preview["lanes"] if lane["id"] == self.z.machine_id.id)
        items = {item["id"]: item for item in lane["items"]}
        self.assertTrue(items[self.z.id]["candidate"] and items[self.y.id]["candidate"])
        self.assertFalse(items[self.z.id]["chosen"])
        self.assertEqual(preview["due"], fields.Datetime.to_string(self.x_test.due_date))
        self.assertEqual(preview["tone"], "secondary")

        preview = dialog.get_preview(self.z.id, self.x_test.id)

        lane = next(lane for lane in preview["lanes"] if lane["id"] == self.z.machine_id.id)
        self.assertTrue(next(item for item in lane["items"] if item["id"] == self.z.id)["chosen"])
        self.assertEqual(preview["tone"], "success")
        self.assertIn(self.z_test.display_name, preview["message"])

        self.x_test.write({"due_date": self.y.starts_at})

        self.assertEqual(dialog.get_preview(self.y.id, self.x_test.id)["tone"], "warning")
        self.assertEqual(self.z.status, "scheduled", "The preview writes nothing")

    def test_preempting_cancels_only_the_booking_and_urgent_work_takes_its_slot(self):
        event = self.z.calendar_event_id
        self.assertTrue(event, "Precondition: Z is on the tester's calendar")

        self.preempt()

        self.assertEqual(self.z.status, "cancelled")
        self.assertEqual(
            (self.z.preempted_by_id, self.z.preempted_reason, self.z.preempted_for_test_id),
            (self.lab_head, REASON, self.x_test),
        )
        self.assertEqual(self.z.preempted_at, TUESDAY)
        self.assertFalse(self.z.calendar_event_id or event.exists() or self.z.room_event_ids)
        # X takes Z's slot at once; Z stays open and goes back to the plan, which finds no slot before its due date.
        self.assertEqual((self.x.status, self.x.starts_at), ("scheduled", WEDNESDAY))
        self.assertEqual(self.z_test.status, "assigned")
        waiting = self.z_test.booking_ids.filtered(lambda booking: booking.status == "proposed")
        self.assertTrue(waiting)
        self.assertFalse(waiting.starts_at)
        self.assertTrue(self.z_test.at_risk)
        self.assertEqual(self.y.status, "scheduled")
        self.assertIn(self.tester.user_id.partner_id, self.notified(self.z))
        self.assert_schedule_invariants(self.x_test | self.z_test | self.y_test)

    def test_urgent_work_already_booked_later_moves_into_the_freed_slot(self):
        self.x._set(
            {
                "status": "scheduled",
                "machine_id": self.z.machine_id.id,
                "starts_at": THURSDAY,
                "ends_at": THURSDAY + RUN,
            }
        )

        self.preempt()

        self.assertEqual(
            self.x_test.booking_ids.filtered(lambda booking: booking.status == "scheduled").starts_at, WEDNESDAY
        )
        self.assertTrue(self.z_test.at_risk)
        self.assert_schedule_invariants(self.x_test | self.z_test | self.y_test)

    def test_preempting_records_its_fields_only(self):
        with self.assertRaises(UserError):
            self.z.with_user(self.lab_head.user_id).write({"preempted_reason": REASON})

    def test_sales_sees_how_many_tests_were_displaced_and_the_earliest_return_date_only(self):
        self.assertEqual(self.sales_read()["preempted_test_count"], 0)

        self.preempt()

        # Z can finish on Thursday morning; two working days of safety margin give Monday.
        values = self.sales_read()
        self.assertEqual((values["preempted_test_count"], values["preempted_earliest_date"]), (1, date(2026, 10, 19)))
        bookings = self.env[MODEL_MACHINE_BOOKING].with_user(self.sales.user_id)
        self.assertFalse(
            bookings.search_read([("id", "=", self.z.id)], ["preempted_reason", "machine_id", "starts_at"])
        )

    def test_a_later_expected_return_date_clears_the_warning(self):
        self.preempt()
        self.assertEqual(self.sales_read()["preempted_test_count"], 1)

        self.env[MODEL_COMMITTED_DATE_CHANGE].create(
            {
                "request_id": self.z_test.sample_id.request_id.id,
                "new_date": "2026-10-20",
                "confirmation": "The customer agreed by phone",
            }
        )

        self.assertEqual(self.sales_read()["preempted_test_count"], 0)
        booking = self.z_test.booking_ids.filtered(lambda item: item.status == "scheduled")
        self.assertEqual(booking.starts_at, THURSDAY)

    def test_new_capacity_clears_the_warning(self):
        self.preempt()

        self.record_overtime()

        self.assertEqual(self.sales_read()["preempted_test_count"], 0)
        self.assertFalse(self.z_test.at_risk)

    def test_a_later_slot_stays_when_the_freed_slot_does_not_place_the_urgent_test_sooner(self):
        self.x._set(
            {
                "status": "scheduled",
                "machine_id": self.z.machine_id.id,
                "starts_at": THURSDAY,
                "ends_at": THURSDAY + RUN,
                "is_pinned": True,
            }
        )
        bookings = type(self.env[MODEL_MACHINE_BOOKING])

        with patch.object(bookings, "_plan", autospec=True):
            self.preempt()

        self.assertEqual(self.z.status, "cancelled")
        self.assertEqual((self.x.status, self.x.starts_at, self.x.is_pinned), ("scheduled", THURSDAY, True))

    def test_a_test_reserved_again_after_its_preemption_is_not_blamed_on_it(self):
        self.preempt()
        self.record_overtime()
        rebooked = self.z_test.booking_ids.filtered(lambda booking: booking.status == "scheduled")
        self.assertTrue(rebooked.reserved_at, "Precondition: the plan reserved Z again")

        # A breakdown later takes Z's slot and puts it at risk again.
        rebooked._set({"status": "proposed", "starts_at": False, "ends_at": False})
        self.z_test.sudo().at_risk = True

        self.assertEqual(self.sales_read()["preempted_test_count"], 0)
