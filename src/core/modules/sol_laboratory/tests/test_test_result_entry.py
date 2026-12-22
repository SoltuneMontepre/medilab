from datetime import timedelta

from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_SAMPLE_TYPE, MODEL_TEST_RESULT


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestTestResultEntry(PlanProposesOnly, ResultCase):
    def test_a_booked_result_takes_the_booking_machine_and_start_and_can_correct_the_start(self):
        booking = self.schedule(self.test, self.tester)

        result = self.enter()

        self.assertEqual(result.machine_id, booking.machine_id)
        self.assertEqual(result.started_at, booking.starts_at)
        self.assertEqual(booking.status, "in_progress")
        result.write({"started_at": MONDAY})
        self.assertEqual(result.started_at, MONDAY)
        self.send(result)
        self.assertEqual(booking.status, "done")

    def test_a_result_entered_before_its_booking_starts_takes_its_entry_as_the_start(self):
        booking = self.schedule(self.test, self.tester)
        entered = booking.starts_at - timedelta(hours=11)

        with freeze_time(entered):
            result = self.enter()
            self.send(result)

        self.assertEqual((result.booking_id, result.started_at), (booking, entered))
        self.assertEqual((booking.status, booking.finished_at), ("done", entered))
        # The measurement never used the slot, so the tester's calendar shows nothing of it.
        self.assertFalse(booking.calendar_event_id | booking.room_event_ids)

    def test_a_result_saved_with_its_start_keeps_the_booking_and_machine(self):
        # The result form sends the start the tester may correct, which must not empty the booking and machine.
        booking = self.schedule(self.test, self.tester)

        result = self.enter(started_at=booking.starts_at)

        self.assertEqual(result.booking_id, booking)
        self.assertEqual(result.machine_id, booking.machine_id)
        self.assertEqual(result.started_at, booking.starts_at)

    def test_a_retest_does_not_take_the_booking_an_earlier_result_was_measured_in(self):
        booking = self.schedule(self.test, self.tester)
        first = self.enter()

        second = self.enter(value=0.009)

        self.assertEqual(first.booking_id, booking)
        self.assertFalse(second.booking_id)
        self.assertFalse(second.machine_id)
        self.assertFalse(second.started_at)

    def test_a_rejected_result_is_retested_in_a_new_booking_the_plan_proposes(self):
        first = self.schedule(self.test, self.tester)
        result = self.enter()
        self.send(result)

        self.as_person(result, self.head).action_reject("The blank was not subtracted.")

        self.env.invalidate_all()
        proposed = self.test.booking_ids.filtered(lambda booking: booking.status == "proposed")
        self.assertEqual((len(proposed), proposed.person_id), (1, self.tester))
        second = self.schedule(self.test, self.tester) - first
        retest = self.enter(value=0.009)
        self.assertEqual((retest.booking_id, retest.started_at), (second, second.starts_at))
        self.assertEqual(result.booking_id, first)
        self.send(retest)
        self.assertEqual(second.status, "done")

    def test_a_result_takes_the_machine_of_the_booking_made_after_its_form_was_opened(self):
        booking = self.schedule(self.test, self.tester)
        stale = booking.machine_id
        rebooked = self.slow if stale == self.fast else self.fast
        booking._set({"machine_id": rebooked.id})

        result = self.enter(machine_id=stale.id)

        self.assertEqual(result.machine_id, rebooked)
        with self.assertRaises(UserError):
            result.with_user(self.tester.user_id).write({"machine_id": stale.id})

    def test_a_result_copies_the_regulation_limit_and_keeps_it(self):
        result = self.enter()

        self.assertTrue(result.limit_max_set)
        self.assertFalse(result.limit_min_set)
        self.assertEqual(result.limit_max, 0.01)
        self.assertEqual(result.limit_unit_id, self.unit)
        self.limit.max_value = 0.05
        result.invalidate_recordset()
        self.assertEqual(result.limit_max, 0.01)

    def test_a_result_on_a_narrower_type_without_its_own_limit_gets_none_and_shows_it_is_missing(self):
        still_water = self.env[MODEL_SAMPLE_TYPE].create({"name": "Still water", "parent_id": self.sample_type.id})
        self.offer(self.parameter, still_water)
        self.sample.sample_type_id = still_water

        result = self.enter(conclusion=False)

        self.assertFalse(result.limit_max_set)
        self.assertFalse(result.limit_unit_id)
        self.assertTrue(result.limit_missing)
        own = self.limit.copy({"sample_type_id": still_water.id, "max_value": 0.02})
        result.invalidate_recordset()
        self.assertEqual(result._regulation_limit(), own)
        self.assertTrue(result.limit_missing, "A limit added later leaves the result's copy as it was.")

    def test_a_result_on_a_sample_with_a_regulation_needs_a_conclusion_before_it_is_sent(self):
        result = self.enter(conclusion=False)

        with self.assertRaises(UserError):
            self.send(result)
        result.conclusion = "pass"
        self.send(result)
        self.assertEqual(result.status, "requested")
        self.assertEqual(self.test.status, "result_entered")

    def test_a_numeric_result_keeps_the_exact_value(self):
        result = self.enter(value=0.1)
        result.flush_recordset()

        self.env.cr.execute("SELECT value::text, (value * 3)::text FROM medilab_test_result WHERE id = %s", [result.id])
        self.assertEqual(self.env.cr.fetchone(), ("0.1", "0.3"))

    def test_a_value_shows_the_decimals_of_its_way_of_testing(self):
        result = self.enter(value=0.01)

        self.assertEqual(result.unit_id, self.unit)
        self.assertEqual(result.value_decimals, 3)
        self.assertEqual(result.value_display, "0.010")

    def test_a_value_sent_with_the_decimals_typed_keeps_its_trailing_zeros_and_unit(self):
        result = self.enter(value=0.01, value_decimals=4)

        self.assertEqual(result.unit_id, self.unit)
        self.assertEqual(result.value_display, "0.0100")

    def test_a_value_typed_with_more_decimals_than_its_way_shows_every_one(self):
        result = self.enter(value=0.0125, value_decimals=0)

        self.assertEqual(result.value_display, "0.0125")
        self.assertEqual(result.measurement_display, f"0.0125 {self.unit.name}")

    def test_the_tester_types_the_value_without_choosing_its_decimals(self):
        views = self.as_person(self.env[MODEL_TEST_RESULT], self.tester).get_views([(False, "form")])
        form = etree.fromstring(views["views"]["form"]["arch"])

        self.assertEqual({node.get("invisible") for node in form.iterfind(".//field[@name='value_decimals']")}, {"1"})
        self.assertIsNone(form.find(".//label[@for='value_decimals']"))

    def test_a_result_not_detected_shows_the_text_the_system_writes(self):
        result = self.enter(value=False, result_kind="not_detected")

        self.assertEqual(result.value_display, "ND")

    def test_a_retest_adds_a_reported_result_and_keeps_the_earlier_one(self):
        first = self.enter()
        second = self.enter(value=0.009)

        self.assertEqual(first.search([("sample_test_id", "=", self.test.id)]).ids, [second.id, first.id])
        self.assertFalse(first.is_reported)
        self.assertTrue(second.is_reported)
        with self.assertRaises(UserError):
            self.send(first)

    def test_entering_a_result_starts_the_test_its_sample_and_request(self):
        self.enter()

        self.assertEqual(self.test.status, "testing")
        self.assertEqual(self.sample.status, "testing")
        self.assertEqual(self.request.status, "testing")

    def test_a_signed_result_cannot_be_changed(self):
        result = self.enter()
        self.send(result)

        with self.assertRaises(UserError):
            self.as_person(result, self.tester).write({"value": 0.002})

    def test_the_copied_limit_of_a_signed_result_cannot_be_changed(self):
        result = self.enter()
        self.send(result)

        for values in ({"limit_max": 999}, {"limit_text": "Any"}, {"unit_id": False}, {"document_version": 9}):
            with self.subTest(values=values), self.assertRaises(UserError):
                self.as_person(result, self.head).write(values)

    def test_no_result_is_entered_while_one_waits_for_approval(self):
        self.send(self.enter())

        with self.assertRaises(UserError):
            self.enter()

    def test_only_the_assignee_of_the_testing_task_enters_its_result(self):
        self.assertFalse(self.test.with_user(self.other_tester.user_id).can_enter_result)
        with self.assertRaises(UserError):
            self.enter(self.other_tester)

        self.assertTrue(self.test.with_user(self.tester.user_id).can_enter_result)
        self.assertTrue(self.enter())

    def test_no_result_is_entered_before_the_testing_task_is_claimed(self):
        arsenic = self.create_parameter("Arsenic (As)", self.group)
        self.offer(arsenic, self.sample_type)
        test = self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": arsenic.id})
        self.testing_task(test)

        for person in (self.tester, self.head):
            with self.subTest(person=person.name), self.assertRaises(UserError):
                self.enter(person, test)

    def test_no_result_is_entered_for_a_sample_not_received(self):
        with self.assertRaises(UserError):
            self.enter(test=self.new_test())

    def test_the_system_sets_the_status_and_who_entered_the_result(self):
        result = self.enter(status="approved", entered_by_id=self.head.user_id.id)

        self.assertEqual(result.status, "none")
        self.assertEqual(result.entered_by_id, self.tester.user_id)
        with self.assertRaises(UserError):
            self.as_person(result, self.tester).write({"status": "approved"})

    def test_a_result_cannot_be_deleted(self):
        result = self.enter()

        with self.assertRaises(AccessError):
            result.with_user(self.env.ref("base.user_admin")).unlink()

    def test_computing_source_without_a_sample_test_leaves_source_fields_empty(self):
        result = self.env["medilab.test.result"].new({})

        result._compute_source()

        self.assertFalse(result.parameter_method_id)
        self.assertFalse(result.sample_type_id)
        self.assertFalse(result.unit_id)
