from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, make_ready, sign_shown
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_EXPECTED_SAMPLING,
    MODEL_HANDOVER_RECORD,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE_ARRIVAL,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id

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
    "handover_record_sample_delete_all",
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
        values = {"quantity": "2 bottles of 1 L", "condition": "good", **values}
        line = record.sample_ids.filtered(lambda line: line.sample_id == sample)
        if line:
            line.write(values)
        else:
            record.write({"sample_ids": [Command.create({"sample_id": sample.id, **values})]})

    def sign(self, record):
        """Have the customer sign once staff removed the samples not handed over."""
        record.sample_ids.filtered(lambda line: not line.condition).unlink()
        sign_shown(record, SIGNATURE_PNG)

    def arrive(self, storage=None):
        return self.task.with_user(self.staff.user_id).action_confirm_arrival(storage)

    def test_starting_the_collection_sets_the_expected_samples_collecting_and_opens_a_draft_record(self):
        record = self.start()

        self.assertEqual(self.task.status, "in_progress")
        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"collecting"})
        self.assertEqual((record.status, record.received_by_id), ("draft", self.staff))
        self.assertEqual(record.request_id, self.request)
        self.assertEqual(record.sample_ids.sample_id, self.request.sample_ids)
        self.assertFalse(record.sample_ids.filtered("condition"))
        self.assertTrue(self.task.with_user(self.staff.user_id).can_confirm_arrival)

    def test_a_sample_brought_to_the_laboratory_is_received_without_ever_collecting(self):
        self.sample.with_user(self.staff.user_id).action_receive("2 bottles of 1 L", "good")
        self.start()

        self.assertEqual(self.sample.status, "received")
        self.assertEqual(self.second.status, "collecting")

    def test_the_customer_signs_only_once_every_listed_sample_is_recorded(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")

        with self.assertRaisesRegex(UserError, "Record the condition of"):
            sign_shown(record, SIGNATURE_PNG)

        self.assertEqual(record.status, "draft")

    def test_confirming_the_arrival_before_the_record_is_signed_is_refused(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")

        with self.assertRaisesRegex(UserError, "Have the customer sign the handover record"):
            self.arrive()

        self.assertEqual(self.sample.status, "collecting")

    def test_the_arrival_receives_the_signed_samples_with_the_record_values_and_the_storage_place(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", quantity="3 bottles of 1 L", condition_note="Cold")
        self.sign(record)

        received = self.arrive("Fridge 2, shelf B")

        self.assertEqual(received, self.sample)
        self.assertEqual(self.sample.status, "received")
        self.assertEqual(
            (self.sample.physical_state, self.sample.received_quantity, self.sample.condition_note),
            ("liquid", "3 bottles of 1 L", "Cold"),
        )
        self.assertEqual(self.sample.storage_location, "Fridge 2, shelf B")
        self.assertEqual(self.sample.received_by_id, self.staff)
        self.assertEqual(self.request.status, "sample_received")
        # The second sample was not handed over: it is still collected and keeps the trip open.
        self.assertEqual(self.second.status, "collecting")
        self.assertEqual(self.task.status, "in_progress")

    def test_the_last_sample_received_finishes_the_collection_task(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        self.record(record, self.second, physical_state="liquid")
        self.sign(record)

        self.env[MODEL_SAMPLE_ARRIVAL].with_user(self.staff.user_id).create({"task_id": self.task.id}).action_confirm()

        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"received"})
        self.assertEqual(self.task.status, "done")

    def test_unusable_and_insufficient_samples_are_settled_when_signed_and_never_received(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", condition="unusable", condition_note="Leaked")
        self.record(record, self.second, condition="insufficient", condition_note="Half a bottle", quantity="500 mL")

        self.sign(record)

        self.assertEqual((self.sample.status, self.sample.condition_note), ("rejected", "Leaked"))
        self.assertEqual((self.second.status, self.second.received_quantity), ("on_hold", "500 mL"))
        with self.assertRaisesRegex(UserError, "Have the customer sign the handover record"):
            self.arrive()
        self.assertFalse((self.sample | self.second).filtered("received_at"))

    def test_a_sample_without_its_physical_state_is_not_received_on_arrival(self):
        self.sample.physical_state = False
        record = self.start()
        self.record(record, self.sample)
        self.sign(record)

        with self.assertRaisesRegex(UserError, "solid, liquid, gas or semi-solid"):
            self.arrive()

    def test_only_the_assignee_who_may_receive_samples_confirms_the_arrival(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        self.sign(record)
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
        self.start().sample_ids.filtered(lambda line: line.sample_id == self.second).unlink()
        record = self.env[MODEL_HANDOVER_RECORD].new({"request_id": self.request.id})

        record._onchange_request_id()

        self.assertEqual(record.sample_ids.sample_id, self.second)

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
        self.assertTrue(as_staff.can_confirm_collection_arrival)
        record = as_staff.action_open_trip_record()
        self.assertEqual((record["res_model"], record["res_id"]), (MODEL_HANDOVER_RECORD, self.task._trip_record().id))
        self.assertEqual(self.task._trip_record().sample_ids.sample_id, self.request.sample_ids)
        arrival = as_staff.action_open_collection_arrival()
        self.assertEqual(
            (arrival["res_model"], arrival["context"]), (MODEL_SAMPLE_ARRIVAL, {"default_task_id": self.task.id})
        )
        arch = self.request.get_view(view_type="form")["arch"]
        for button in ("action_start_collection", "action_open_trip_record", "action_open_collection_arrival"):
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
        self.assertTrue(as_staff.can_confirm_collection_arrival)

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

    def test_marking_the_trip_done_is_refused_while_signed_samples_wait_for_their_arrival(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        self.sign(record)
        task = self.task.with_user(self.staff.user_id)

        self.assertTrue(task.awaits_arrival)
        self.assertFalse(task._mobile_actions()["done"])
        with self.assertRaisesRegex(UserError, "Samples Arrived"):
            task.action_done()

        self.assertEqual((self.task.status, self.sample.status), ("in_progress", "collecting"))

    def test_marking_the_trip_done_puts_the_samples_not_handed_over_back_to_expected(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        self.sign(record)
        self.arrive()
        task = self.task.with_user(self.staff.user_id)
        self.assertFalse(task.awaits_arrival)

        task.action_done()

        self.assertEqual(self.task.status, "done")
        self.assertEqual((self.sample.status, self.second.status), ("received", "expected"))

    def test_cancelling_the_trip_follows_the_same_rules_as_marking_it_done(self):
        record = self.start()
        self.record(record, self.sample, physical_state="liquid")
        self.sign(record)

        with self.assertRaisesRegex(UserError, "Samples Arrived"):
            self.task.action_cancel()
        self.arrive()
        self.task.action_cancel()

        self.assertEqual(self.task.status, "cancelled")
        self.assertEqual((self.sample.status, self.second.status), ("received", "expected"))

    def test_a_sample_handed_over_short_waits_for_the_next_collection(self):
        for number in (1, 2):
            self.env[MODEL_EXPECTED_SAMPLING].create(
                {"sample_id": self.sample.id, "group_number": number, "container_type": f"PET bottle {number}"}
            )
        record = self.start()
        self.record(record, self.sample, physical_state="liquid", actual_count=1)
        self.record(record, self.second, physical_state="liquid")
        self.sign(record)
        self.arrive()

        self.assertEqual((self.sample.status, self.sample.missing_count), ("received", 1))
        self.assertEqual(self.task.status, "done")
        later = self.task.copy({"status": "assigned", "assignee_id": self.staff.id})
        later.with_user(self.staff.user_id).action_start()
        second_record = later._trip_record().with_user(self.staff.user_id)
        self.assertNotEqual(second_record, record)
        self.assertEqual(self.sample.status, "received")
        self.record(second_record, self.sample, quantity="1 bottle of 1 L")
        self.assertEqual(second_record.sample_ids.expected_count, 1)

        self.sign(second_record)

        self.assertEqual(self.sample.missing_count, 0)
        self.assertEqual(later.status, "done")
