import base64

from odoo.fields import Command
from odoo.tests import tagged

from .mobile_phones import PhoneCalls, phone_person
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST, NOT_FOUND, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_EXPECTED_SAMPLING,
    MODEL_HANDOVER_RECORD,
    MODEL_PACKAGING_TYPE,
    MODEL_SAMPLE,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id

# The customer's handwritten signature as the phone draws it: a PNG.
SIGNATURE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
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
    "customer_read_all",
)
AT_SITE = {"physical_state": "liquid", "condition": "good", "actual_count": 2}


@tagged("post_install", "-at_install")
class TestMedilabMobileCollection(PhoneCalls, RequestCase):
    """A collection trip on Medilab Mobile: sample delivery staff start the collection, record each sample at the
    customer's site on the draft handover record, have the customer sign it and confirm the samples' arrival."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.bottle = cls.env.ref("sol_laboratory.packaging_type_bottle")
        cls.jar = cls.env.ref("sol_laboratory.packaging_type_jar")
        cls.staff = phone_person(cls.env, "Le Thi Lan", "lan.trip", None, STAFF_PERMISSIONS)
        cls.reader = phone_person(cls.env, "Pham Van Doc", "doc.trip", None, ("handover_record_read_all",))
        cls.other = cls.env[MODEL_SAMPLE].create(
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

    def start(self):
        return self.answered(self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/start"))

    def at_site(self, record_id, sample, person=None, **values):
        """Record the sample at the site, in bottles unless the values say otherwise."""
        body = {**AT_SITE, "packaging_type_id": self.bottle.id, **values}
        return self.on_phone(person or self.staff, "PUT", f"/handover-records/{record_id}/samples/{sample.id}", body)

    def sign(self, record_id):
        self.answered(self.confirm_signing(self.staff))
        preview = self.answered(self.on_phone(self.staff, "GET", f"/handover-records/{record_id}/preview"))
        body = {"signature": base64.b64encode(SIGNATURE).decode(), "confirmed": True, "preview_token": preview["token"]}
        return self.answered(self.on_phone(self.staff, "POST", f"/handover-records/{record_id}/sign", body))

    def test_starting_on_the_phone_shows_the_samples_collecting_with_the_draft_record(self):
        before = self.answered(self.on_phone(self.staff, "GET", f"/tasks/{self.task.id}"))
        started = self.start()

        self.assertIsNone(before["handover_record_id"])
        self.assertEqual(set(self.request.sample_ids.mapped("status")), {"collecting"})
        self.assertEqual({sample["status"] for sample in started["samples"]}, {"collecting"})
        self.assertTrue(started["handover_record_id"])
        self.assertTrue(started["actions"]["arrive"])
        self.assertFalse(any(sample["recorded"] for sample in started["samples"]))

    def test_staff_record_a_sample_at_the_site_on_the_draft_record(self):
        record_id = self.start()["handover_record_id"]

        record = self.answered(self.at_site(record_id, self.sample))
        changed = self.answered(self.at_site(record_id, self.sample, actual_count=3, packaging_type_id=self.jar.id))
        task = self.answered(self.on_phone(self.staff, "GET", f"/tasks/{self.task.id}"))

        self.assertTrue(record["can_record"])
        line = next(line for line in changed["samples"] if line["sample_id"] == self.sample.id)
        self.assertEqual(
            (line["sample_id"], line["physical_state_code"], line["packaging_type_id"], line["condition_code"]),
            (self.sample.id, "liquid", self.jar.id, "good"),
        )
        self.assertEqual((line["actual_count"], line["packaging_type"]), (3, "Jar"))
        self.assertNotIn("quantity", line)
        self.assertEqual({sample["id"]: sample["recorded"] for sample in task["samples"]}[self.sample.id], True)

    def test_a_sample_not_in_good_condition_needs_a_note_and_another_request_sample_is_not_found(self):
        record_id = self.start()["handover_record_id"]
        foreign = self.create_request().sample_ids

        refused = self.at_site(record_id, self.sample, condition="unusable")
        missing = self.at_site(record_id, foreign)
        reader = self.at_site(record_id, self.sample, person=self.reader)

        self.assertApiRefused(ACTION_REFUSED, refused)
        self.assertApiRefused(NOT_FOUND, missing)
        self.assertApiRefused(PERMISSION_DENIED, reader)

    def test_confirming_the_arrival_is_refused_until_the_record_is_signed_then_receives_the_samples(self):
        record_id = self.start()["handover_record_id"]
        self.answered(self.at_site(record_id, self.sample))

        refused = self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/samples-arrived", {})
        self.sign(record_id)
        arrived = self.answered(
            self.on_phone(
                self.staff, "POST", f"/tasks/{self.task.id}/samples-arrived", {"storage_location": "Fridge 2"}
            )
        )

        self.assertApiRefused(ACTION_REFUSED, refused)
        statuses = {sample["id"]: sample["status"] for sample in arrived["samples"]}
        self.assertEqual(statuses, {self.sample.id: "received", self.other.id: "expected"})
        self.assertEqual(
            (
                self.sample.received_count,
                self.sample.packaging_type_id,
                self.sample.storage_location,
                self.sample.physical_state,
            ),
            (2, self.bottle, "Fridge 2", "liquid"),
        )
        # The arrival ended the trip, which still opens the record the customer signed.
        self.assertEqual(arrived["status"], "done")
        self.assertEqual((arrived["handover_record_id"], arrived["handover_record_signed"]), (record_id, True))

    def test_a_collection_task_offers_no_mark_done_on_its_screen_or_in_the_day(self):
        self.start()

        task = self.answered(self.on_phone(self.staff, "GET", f"/tasks/{self.task.id}"))
        day = self.answered(self.on_phone(self.staff, "GET", "/tasks/today"))
        refused = self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/done")

        self.assertFalse(task["actions"]["done"])
        listed = [each for name in ("next_up", "planned_today") for each in day[name] if each["id"] == self.task.id]
        self.assertTrue(listed)
        self.assertFalse(any(each["actions"]["done"] for each in listed))
        self.assertApiRefused(ACTION_REFUSED, refused)
        self.assertEqual(self.task.status, "in_progress")

    def test_a_failed_collection_on_the_phone_needs_a_reason_and_cancels_the_task(self):
        record_id = self.start()["handover_record_id"]
        path = f"/tasks/{self.task.id}/collection-failed"

        blank = self.on_phone(self.staff, "POST", path, {"reason": " "})
        failed = self.answered(self.on_phone(self.staff, "POST", path, {"reason": "Nobody was at the site"}))

        self.assertApiRefused(ACTION_REFUSED, blank)
        self.assertEqual((failed["status"], failed["cancel_reason"]), ("cancelled", "Nobody was at the site"))
        self.assertFalse(failed["actions"]["fail"])
        self.assertEqual({sample["status"] for sample in failed["samples"]}, {"expected"})
        self.assertFalse(self.env[MODEL_HANDOVER_RECORD].browse(record_id).exists())

    def test_a_failed_collection_is_not_offered_once_the_record_is_signed(self):
        record_id = self.start()["handover_record_id"]
        self.answered(self.at_site(record_id, self.sample))
        self.sign(record_id)

        task = self.answered(self.on_phone(self.staff, "GET", f"/tasks/{self.task.id}"))
        refused = self.on_phone(
            self.staff, "POST", f"/tasks/{self.task.id}/collection-failed", {"reason": "Nobody was at the site"}
        )

        self.assertFalse(task["actions"]["fail"])
        self.assertTrue(task["handover_record_signed"])
        self.assertEqual(task["handover_record_id"], record_id)
        self.assertApiRefused(ACTION_REFUSED, refused)

    def test_a_received_sample_handed_over_short_is_recorded_on_the_next_record(self):
        for number in (1, 2):
            self.env[MODEL_EXPECTED_SAMPLING].create(
                {"sample_id": self.sample.id, "group_number": number, "container_type": f"PET bottle {number}"}
            )
        record_id = self.start()["handover_record_id"]
        self.answered(self.at_site(record_id, self.sample, actual_count=1))
        self.answered(self.at_site(record_id, self.other))
        self.sign(record_id)
        self.answered(self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/samples-arrived", {}))
        later = self.env[MODEL_HANDOVER_RECORD].create(
            {
                "request_id": self.request.id,
                "handed_over_by_name": "Tran Van Khach",
                "received_by_id": self.staff.id,
                "sample_ids": [Command.create({"sample_id": self.sample.id})],
            }
        )

        recorded = self.answered(self.at_site(later.id, self.sample, actual_count=1))
        refused = self.at_site(later.id, self.other)

        [line] = recorded["samples"]
        self.assertEqual((line["sample_id"], line["actual_count"]), (self.sample.id, 1))
        self.assertEqual(later.sample_ids.expected_count, 1)
        self.assertApiRefused(ACTION_REFUSED, refused)

    def test_a_person_who_may_not_receive_samples_is_refused_the_arrival(self):
        record_id = self.start()["handover_record_id"]
        self.answered(self.at_site(record_id, self.sample))
        self.sign(record_id)
        self.staff.permission_ids = [
            Command.unlink(persisted_id(self.env.ref("sol_laboratory.permission_sample_handover_create_all")))
        ]

        refused = self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/samples-arrived", {})

        self.assertApiRefused(PERMISSION_DENIED, refused)
        self.assertEqual(self.sample.status, "collecting")

    def test_staff_choose_an_active_packaging_type_and_type_no_amount(self):
        self.jar.active = False
        record_id = self.start()["handover_record_id"]

        offered = self.answered(self.on_phone(self.staff, "GET", "/packaging-types"))["packaging_types"]
        archived = self.at_site(record_id, self.sample, packaging_type_id=self.jar.id)
        unknown = self.at_site(record_id, self.sample, packaging_type_id=0)
        amount = self.at_site(record_id, self.sample, quantity="2 bottles of 1 L")

        self.assertEqual([packaging["id"] for packaging in offered], self.env[MODEL_PACKAGING_TYPE].search([]).ids)
        self.assertEqual(offered[0], {"id": self.bottle.id, "name": "Bottle"})
        self.assertNotIn(self.jar.id, [packaging["id"] for packaging in offered])
        for refused in (archived, unknown, amount):
            self.assertApiRefused(INVALID_REQUEST, refused)
        self.assertFalse(self.sample.handover_line_ids.filtered("condition"))

    def test_a_line_shows_the_expected_containers_and_amounts_to_a_person_who_reads_expected_sampling(self):
        self.env[MODEL_EXPECTED_SAMPLING].create(
            {"sample_id": self.sample.id, "group_number": 1, "container_type": "PET bottle", "amount": 500}
        )
        record_id = self.start()["handover_record_id"]

        hidden = self.answered(self.on_phone(self.staff, "GET", f"/handover-records/{record_id}"))
        self.staff.permission_ids = [
            Command.link(persisted_id(self.env.ref("sol_laboratory.permission_expected_sampling_read_all")))
        ]
        shown = self.answered(self.on_phone(self.staff, "GET", f"/handover-records/{record_id}"))

        def line(record):
            return next(line for line in record["samples"] if line["sample_id"] == self.sample.id)

        self.assertEqual(line(hidden)["expected_sampling"], [])
        self.assertEqual(
            line(shown)["expected_sampling"], [{"container_type": "PET bottle", "amount": 500, "unit": ""}]
        )
