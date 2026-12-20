from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import Form, tagged

from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, make_ready, sign_shown
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_COLLECTION_START,
    MODEL_EXPECTED_SAMPLING,
    MODEL_HANDOVER_RECORD,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE_ARRIVAL,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import DEPARTMENT_HANDOVER_CODE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

# What sample delivery staff may do on a collection trip, as the demo staff may.
STAFF_PERMISSIONS = (
    "test_request_read_all",
    "sample_read_all",
    "sample_handover_create_all",
    "handover_record_read_all",
    "handover_record_create_all",
    "handover_record_edit_all",
    "handover_record_sample_read_all",
    "handover_record_sample_create_all",
    "handover_record_sample_edit_all",
)


@tagged("post_install", "-at_install")
class TestCollectionTrip(RequestCase):
    """A collection at the customer's site: starting the collection task sets the request's expected samples
    collecting, staff record each sample on the draft handover record, the customer signs it, and confirming the
    arrival receives the samples with what the signed record holds."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.staff = make_ready(cls.person("Le Thi Lan", "lan.trip", STAFF_PERMISSIONS))
        cls.second = cls.env["medilab.sample"].create(
            {
                "request_id": cls.request.id,
                "customer_sample_name": "Lavie bottled water 500 mL",
                "sample_type_id": cls.sample_type.id,
                "test_ids": [Command.create({"parameter_id": cls.parameter.id})],
            }
        )
        cls.task = cls.env[MODEL_TASK].create(
            {
                "type_id": cls.env.ref("sol_laboratory.task_type_sample_collection").id,
                "name": "Collect the bottled water",
                "assignee_id": cls.staff.id,
                "document_model": cls.request._name,
                "document_id": cls.request.id,
            }
        )

    @classmethod
    def person(cls, name, login, permissions):
        return cls.env[MODEL_PERSON].create(
            {
                "name": name,
                "login": login,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(reference_as(cls.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code}"))
                            for code in permissions
                        ]
                    )
                ],
            }
        )

    def start(self):
        self.task.with_user(self.staff.user_id).action_start()
        return self.task._trip_record().with_user(self.staff.user_id)

    def record(self, record, sample, **values):
        """Record the sample at the site on its line of the record, which starting the trip listed, or a new one."""
        values = {
            "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id,
            "condition": "good",
            **values,
        }
        line = record.sample_ids.filtered(lambda line: line.sample_id == sample)
        if line:
            line.write(values)
        else:
            record.write({"sample_ids": [Command.create({"sample_id": sample.id, **values})]})

    def arrive(self, storage=None):
        return self.task.with_user(self.staff.user_id).action_confirm_arrival(storage)

    def test_starting_the_collection_sets_the_expected_samples_collecting_and_opens_a_draft_record(self):
        record = self.start()

        self.assertEqual(self.task.status, "in_progress")
        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"collecting"})
        self.assertEqual((record.status, record.received_by_id), ("draft", self.staff))
        self.assertEqual(record.request_id, self.request)
        # The record lists the trip's samples for staff to record at the site.
        self.assertEqual(record.sample_ids.sample_id, self.request.sample_ids)
        self.assertFalse(any(record.sample_ids.mapped("condition")))
        self.assertTrue(self.task.with_user(self.staff.user_id).can_confirm_arrival)

    def test_start_preview_shows_the_samples_without_starting_the_trip(self):
        staff = self.staff.user_id
        action = assert_instance(self.request.with_user(staff).action_open_start_collection(), dict)
        wizard = self.env[MODEL_COLLECTION_START].with_user(staff).with_context(**action["context"]).create({})

        self.assertEqual(action["res_model"], MODEL_COLLECTION_START)
        self.assertEqual(wizard.sample_ids, self.request.sample_ids)
        self.assertEqual(set(wizard.sample_ids.mapped("status")), {"expected"})
        self.assertEqual(self.task.status, "assigned")
        self.assertFalse(self.task._trip_record())

        wizard.action_confirm()
        self.assertEqual(self.task.status, "in_progress")
        self.assertEqual(self.task._trip_record().sample_ids.sample_id, wizard.sample_ids)

    def test_starting_the_trip_lists_its_samples_on_the_draft_record_the_collector_already_has(self):
        draft = self.env[MODEL_HANDOVER_RECORD].create(
            {
                "request_id": self.request.id,
                "handed_over_by_name": "Nguyen Thi Lan",
                "received_by_id": self.staff.id,
                "sample_ids": [Command.create({"sample_id": self.sample.id})],
            }
        )
        jar = self.env.ref("sol_laboratory.packaging_type_jar")
        self.record(draft, self.sample, physical_state="liquid", actual_count=3, packaging_type_id=jar.id)

        record = self.start()

        self.assertEqual(record, draft)
        self.assertEqual(record.sample_ids.sample_id, self.request.sample_ids)
        recorded = record.sample_ids.filtered(lambda line: line.sample_id == self.sample)
        self.assertEqual((recorded.actual_count, recorded.packaging_type_id, recorded.condition), (3, jar, "good"))
        self.assertFalse((record.sample_ids - recorded).condition)

    def test_a_sample_not_recorded_at_the_site_leaves_the_record_when_the_customer_signs(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")

        sign_shown(record, SIGNATURE_PNG)

        self.assertEqual(record.sample_ids.sample_id, self.sample)
        self.assertEqual(self.second.status, "collecting")
        self.arrive()
        self.assertEqual((self.sample.status, self.second.status), ("received", "expected"))

    def test_a_sample_recorded_without_its_packaging_is_refused_at_signing(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", packaging_type_id=False)

        with self.assertRaisesRegex(UserError, "Choose the packaging"):
            sign_shown(record, SIGNATURE_PNG)

        self.assertEqual(record.status, "draft")

    def test_a_sample_brought_to_the_laboratory_is_received_without_ever_collecting(self):
        self.sample.with_user(self.staff.user_id).action_receive(
            2, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )
        self.start()

        self.assertEqual(self.sample.status, "received")
        self.assertEqual(self.second.status, "collecting")

    def test_a_record_made_by_hand_names_the_trip_draft_that_already_lists_the_samples(self):
        trip = self.start()

        form = Form(self.env[MODEL_HANDOVER_RECORD].with_user(self.staff.user_id))
        form.request_id = self.request

        self.assertEqual(form.received_by_id, self.staff)
        self.assertFalse(form.sample_ids)
        self.assertIn(trip.code, str(form.other_draft_notice))

    def test_samples_arrived_gives_the_staff_a_task_to_hand_them_over(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)

        self.arrive()

        task = self.env[MODEL_TASK].search(
            [
                ("type_id.code", "=", DEPARTMENT_HANDOVER_CODE),
                ("document_model", "=", self.request._name),
                ("document_id", "=", self.request.id),
            ]
        )
        self.assertEqual((self.task.status, task.assignee_id, task.status), ("done", self.staff, "assigned"))

    def test_confirming_the_arrival_before_the_record_is_signed_is_refused(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")

        with self.assertRaisesRegex(UserError, "Have the customer sign the handover record"):
            self.arrive()

        self.assertEqual(self.sample.status, "collecting")

    def test_undoing_the_start_returns_the_samples_and_the_task_until_the_customer_signs(self):
        record = self.start()
        staff_task = self.task.with_user(self.staff.user_id)
        with self.assertRaisesRegex(UserError, "are being collected"):
            self.request.action_cancel()

        staff_task.action_undo_collection_start()

        self.assertEqual(self.task.status, "assigned")
        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"expected"})
        self.assertFalse(record.exists())

        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)
        with self.assertRaisesRegex(UserError, "confirm the samples' arrival"):
            staff_task.action_undo_collection_start()

    def test_the_arrival_is_offered_only_once_the_customer_signed_the_record(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        staff_task = self.task.with_user(self.staff.user_id)
        self.assertFalse(staff_task.trip_signed)

        sign_shown(record, SIGNATURE_PNG)
        self.task.invalidate_recordset(["trip_signed"])

        self.assertTrue(staff_task.trip_signed)

    def test_the_arrival_receives_the_signed_samples_with_the_record_values_and_the_storage_place(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", actual_count=3, condition_note="Cold")
        sign_shown(record, SIGNATURE_PNG)

        received = self.arrive("Fridge 2, shelf B")

        self.assertEqual(received, self.sample)
        self.assertEqual(self.sample.status, "received")
        self.assertEqual(
            (
                self.sample.physical_state,
                self.sample.received_count,
                self.sample.packaging_type_id,
                self.sample.condition_note,
            ),
            ("liquid", 3, self.env.ref("sol_laboratory.packaging_type_bottle"), "Cold"),
        )
        self.assertEqual(self.sample.storage_location, "Fridge 2, shelf B")
        self.assertEqual(self.sample.received_by_id, self.staff)
        self.assertEqual(self.request.status, "sample_received")
        # The arrival ends the trip: the second sample was not handed over and waits for another collection.
        self.assertEqual(self.second.status, "expected")
        self.assertEqual(self.task.status, "done")
        self.assertEqual(self.task._trip_record(), record)

    def test_arrival_preview_shows_samples_received_and_left_expected(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", actual_count=3)
        sign_shown(record, SIGNATURE_PNG)
        arrival = self.env[MODEL_SAMPLE_ARRIVAL].with_user(self.staff.user_id).create({"task_id": self.task.id})

        self.assertEqual(arrival.receiving_line_ids.sample_id, self.sample)
        self.assertEqual(arrival.receiving_line_ids.actual_count, 3)
        self.assertFalse(self.sample.received_count)
        self.assertEqual(arrival.uncollected_sample_ids, self.second)

    def test_the_last_sample_received_finishes_the_collection_task(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        self.record(record, self.second, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)

        self.env[MODEL_SAMPLE_ARRIVAL].with_user(self.staff.user_id).create({"task_id": self.task.id}).action_confirm()

        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"received"})
        self.assertEqual(self.task.status, "done")

    def test_unusable_and_insufficient_samples_are_settled_when_signed_and_never_received(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", condition="unusable", condition_note="Leaked")
        self.record(
            record,
            self.second,
            condition="insufficient",
            condition_note="Half a bottle",
            packaging_type_id=self.env.ref("sol_laboratory.packaging_type_jar").id,
        )

        sign_shown(record, SIGNATURE_PNG)

        self.assertEqual((self.sample.status, self.sample.condition_note), ("rejected", "Leaked"))
        self.assertEqual(
            (self.second.status, self.second.received_count, self.second.packaging_type_id),
            ("on_hold", 1, self.env.ref("sol_laboratory.packaging_type_jar")),
        )
        # Nothing is left to bring back: signing ended the trip.
        self.assertEqual(self.task.status, "done")
        with self.assertRaisesRegex(UserError, "Start the collection"):
            self.arrive()
        self.assertFalse((self.sample | self.second).filtered("received_at"))

    def test_a_sample_rejected_at_the_site_cancels_its_tests_and_a_held_one_keeps_them(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", condition="unusable", condition_note="Leaked")
        self.record(record, self.second, condition="insufficient", condition_note="Half a bottle")

        sign_shown(record, SIGNATURE_PNG)

        self.assertEqual(set(self.sample.test_ids.mapped("status")), {"cancelled"})
        self.assertEqual(set(self.second.test_ids.mapped("status")), {"waiting"})

    def test_a_sample_without_its_physical_state_is_not_received_on_arrival(self):
        self.sample.physical_state = False
        record = self.start()
        self.record(record, self.sample)
        sign_shown(record, SIGNATURE_PNG)

        with self.assertRaisesRegex(UserError, "solid, liquid, gas or semi-solid"):
            self.arrive()

    def test_only_the_assignee_who_may_receive_samples_confirms_the_arrival(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)
        other = self.person("Tran Van Binh", "binh.trip", STAFF_PERMISSIONS)

        with self.assertRaises((AccessError, UserError)):
            self.task.with_user(other.user_id).action_confirm_arrival()
        self.staff.permission_ids = [
            Command.unlink(persisted_id(self.env.ref("sol_laboratory.permission_sample_handover_create_all")))
        ]
        with self.assertRaises(AccessError):
            self.arrive()
        self.assertEqual(self.sample.status, "collecting")

    def test_a_new_record_lists_the_collecting_samples_still_to_hand_over(self):
        self.start()
        beside_the_trip_record = self.env[MODEL_HANDOVER_RECORD].new({"request_id": self.request.id})
        beside_the_trip_record._onchange_request_id()
        listed_beside_the_trip_record = beside_the_trip_record.sample_ids.sample_id
        self.task._trip_record().unlink()
        self.env.invalidate_all()
        record = self.env[MODEL_HANDOVER_RECORD].new({"request_id": self.request.id})

        record._onchange_request_id()

        self.assertFalse(listed_beside_the_trip_record)
        self.assertEqual(record.sample_ids.sample_id, self.request.sample_ids)

    def test_the_request_the_collection_task_opens_offers_its_collector_the_trip_actions(self):
        as_staff = self.request.with_user(self.staff.user_id)
        opened = self.task.with_user(self.staff.user_id).action_open_document()
        self.assertEqual((opened["res_model"], opened["res_id"]), (self.request._name, self.request.id))
        self.assertTrue(as_staff.can_start_collection)
        self.assertFalse(as_staff.can_confirm_collection_arrival)

        as_staff.action_start_collection()

        self.assertEqual(self.task.status, "in_progress")
        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"collecting"})
        as_staff.invalidate_recordset()
        self.assertFalse(as_staff.can_start_collection)
        self.assertTrue(as_staff.can_open_trip_record)
        # Samples Arrived comes after the customer signs the handover record.
        self.assertFalse(as_staff.can_confirm_collection_arrival)
        record = as_staff.action_open_trip_record()
        self.assertEqual((record["res_model"], record["res_id"]), (MODEL_HANDOVER_RECORD, self.task._trip_record().id))
        self.assertEqual(self.task._trip_record().sample_ids.sample_id, self.request.sample_ids)
        arrival = as_staff.action_open_collection_arrival()
        self.assertEqual(
            (arrival["res_model"], arrival["context"]), (MODEL_SAMPLE_ARRIVAL, {"default_task_id": self.task.id})
        )
        arch = self.request.get_view(view_type="form")["arch"]
        for button in ("action_open_start_collection", "action_open_trip_record", "action_open_collection_arrival"):
            self.assertIn(f'name="{button}"', arch)

    def test_samples_of_a_draft_request_being_collected_offer_no_samples_arrived(self):
        request = self.create_request()
        task = self.task.copy({"document_id": request.id})
        as_staff = request.with_user(self.staff.user_id)
        task.with_user(self.staff.user_id).action_start()

        self.assertEqual(request.sample_ids.status, "collecting")
        self.assertFalse(task.with_user(self.staff.user_id).can_confirm_arrival)
        self.assertFalse(as_staff.can_confirm_collection_arrival)
        request.action_confirm()
        task.invalidate_recordset()
        as_staff.invalidate_recordset()
        self.assertTrue(task.with_user(self.staff.user_id).can_confirm_arrival)
        self.assertFalse(as_staff.can_confirm_collection_arrival)

    def test_only_the_collector_sees_the_trip_actions_on_the_request(self):
        other = self.person("Tran Van Binh", "binh.trip", STAFF_PERMISSIONS)
        as_other = self.request.with_user(other.user_id)

        self.assertFalse(as_other.can_start_collection)
        with self.assertRaisesRegex(UserError, "no collection"):
            as_other.action_start_collection()
        self.start()
        as_other.invalidate_recordset()
        self.assertFalse(as_other.can_open_trip_record or as_other.can_confirm_collection_arrival)
        self.assertEqual(self.request.sample_ids.mapped("status"), ["collecting", "collecting"])

    def test_a_collection_task_is_never_marked_done_by_hand(self):
        task = self.task.with_user(self.staff.user_id)
        self.assertFalse(task._mobile_actions()["done"])
        with self.assertRaisesRegex(UserError, "ends when its samples arrive"):
            task.action_done()

        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)

        self.assertFalse(task._mobile_actions()["done"])
        with self.assertRaisesRegex(UserError, "ends when its samples arrive"):
            task.action_done()
        self.assertEqual((self.task.status, self.sample.status), ("in_progress", "collecting"))

    def test_the_task_keeps_opening_its_signed_record_until_and_after_the_arrival(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)
        task = self.task.with_user(self.staff.user_id)

        self.assertEqual(self.task._trip_record(), record)
        self.assertTrue(task.can_open_trip_record)
        self.assertEqual(task.action_open_trip_record()["res_id"], record.id)
        self.assertTrue(task._mobile_detail()["handover_record_signed"])
        self.arrive()
        task.invalidate_recordset()

        self.assertEqual(self.task.status, "done")
        self.assertTrue(task.can_open_trip_record)
        self.assertEqual(task.action_open_trip_record()["res_id"], record.id)

    def test_a_failed_collection_releases_its_samples_and_cancels_the_task_with_its_reason(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        task = self.task.with_user(self.staff.user_id)
        self.assertTrue(task.can_fail_collection)
        self.assertTrue(task._mobile_actions()["fail"])

        task.action_collection_failed("  Nobody was at the site  ")

        self.assertEqual((self.task.status, self.task.cancel_reason), ("cancelled", "Nobody was at the site"))
        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"expected"})
        self.assertFalse(record.exists())
        self.assertTrue(self.task._collection_failed())
        self.assertEqual(task._mobile_detail()["cancel_reason"], "Nobody was at the site")

    def test_a_failed_collection_needs_a_reason(self):
        self.start()

        with self.assertRaisesRegex(UserError, "reason"):
            self.task.with_user(self.staff.user_id).action_collection_failed("   ")

        self.assertEqual(self.task.status, "in_progress")

    def test_a_failed_collection_is_refused_once_the_customer_signed_a_record_of_the_trip(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)
        task = self.task.with_user(self.staff.user_id)

        self.assertFalse(task.can_fail_collection)
        self.assertFalse(task._mobile_actions()["fail"])
        with self.assertRaisesRegex(UserError, "Samples Arrived"):
            task.action_collection_failed("Nobody was at the site")
        self.assertEqual((self.task.status, self.sample.status), ("in_progress", "collecting"))

    def test_only_the_collector_records_a_failed_collection_of_a_started_trip(self):
        task = self.task.with_user(self.staff.user_id)
        self.assertFalse(task.can_fail_collection)
        with self.assertRaisesRegex(UserError, "Start the collection"):
            task.action_collection_failed("Nobody was at the site")
        self.start()
        other = self.person("Tran Van Binh", "binh.trip", STAFF_PERMISSIONS)

        with self.assertRaises((AccessError, UserError)):
            self.task.with_user(other.user_id).action_collection_failed("Nobody was at the site")
        self.assertEqual(self.task.status, "in_progress")

    def test_the_request_offers_its_collector_the_collection_failed_dialog(self):
        self.start()
        as_staff = self.request.with_user(self.staff.user_id)
        self.assertTrue(as_staff.can_fail_collection)

        action = as_staff.action_open_collection_failure()
        dialog = (
            self.env[action["res_model"]]
            .with_user(self.staff.user_id)
            .with_context(action["context"])
            .create({"reason": "The samples were not ready"})
        )
        dialog.action_confirm()

        self.assertEqual((self.task.status, self.task.cancel_reason), ("cancelled", "The samples were not ready"))
        self.assertIn('name="action_open_collection_failure"', self.request.get_view(view_type="form")["arch"])

    def test_cancelling_the_trip_is_refused_while_signed_samples_wait_for_their_arrival(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)

        with self.assertRaisesRegex(UserError, "Samples Arrived"):
            self.task.action_cancel()

        self.assertEqual((self.task.status, self.sample.status), ("in_progress", "collecting"))

    def test_cancelling_a_trip_before_anything_is_signed_puts_its_samples_back_to_expected(self):
        self.start()

        self.task.action_cancel()

        self.assertEqual(self.task.status, "cancelled")
        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"expected"})

    def test_a_sample_handed_over_short_waits_for_the_next_collection(self):
        for number in (1, 2):
            self.env[MODEL_EXPECTED_SAMPLING].create(
                {"sample_id": self.sample.id, "group_number": number, "container_type": f"PET bottle {number}"}
            )
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", actual_count=1)
        self.record(record, self.second, physical_state="liquid")
        sign_shown(record, SIGNATURE_PNG)
        self.arrive()

        self.assertEqual((self.sample.status, self.sample.missing_count), ("received", 1))
        self.assertEqual(self.task.status, "done")
        later = self.task.copy({"status": "assigned", "assignee_id": self.staff.id})
        later.with_user(self.staff.user_id).action_start()
        second_record = later._trip_record().with_user(self.staff.user_id)
        self.assertNotEqual(second_record, record)
        self.assertEqual(self.sample.status, "received")
        self.record(second_record, self.sample, actual_count=1)
        self.assertEqual(second_record.sample_ids.expected_count, 1)

        sign_shown(second_record, SIGNATURE_PNG)

        self.assertEqual(self.sample.missing_count, 0)
        self.assertEqual(later.status, "done")
