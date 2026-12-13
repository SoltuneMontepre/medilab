import base64
from datetime import date, datetime, time, timedelta

from lxml import etree
from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools import mute_logger
from odoo.tools.misc import format_datetime

from .audit_case import AuditLookup
from .mobile_phones import PhoneCalls, phone_person
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_HANDOVER_RECORD,
    MODEL_LABORATORY_DEVICE,
    MODEL_PARAMETER_METHOD,
    MODEL_PERSON,
    MODEL_ROLE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_SCAN,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE, SAMPLE_TEST_CODE
from odoo.addons.sol_laboratory.services.record_id import persisted_ids

# The customer's handwritten signature as the phone draws it: a PNG.
SIGNATURE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
# What sample delivery staff may do: have handover records signed on the phone and record the receipt of samples.
DELIVERY_PERMISSIONS = (
    "handover_record_read_all",
    "handover_record_edit_all",
    "handover_record_sample_read_all",
    "test_request_read_all",
    "customer_read_all",
    "sample_read_all",
    "sample_handover_create_all",
    "sample_test_read_all",
)
# What a person of a testing department needs to scan the label of a sample handed over to the department.
SCANNER_PERMISSIONS = ("sample_read_all", "sample_handover_read_own_department", "sample_handover_edit_own_department")


@tagged("post_install", "-at_install")
class TestUnitWf02(AuditLookup, PhoneCalls, RequestCase):
    """Sample reception and handover: the sample delivery staff Vo Van Tai receives a confirmed request's sample tested
    for lead in Chemistry, has the customer sign the handover record on the phone and claims collection tasks; the
    departments that test the sample scan its label."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.delivery_role = cls.env[MODEL_ROLE].create({"code": "sample_delivery", "name": "Sample delivery staff"})
        cls.collection_type = cls.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1)
        cls.collection_type.write({"route": "role", "role_id": cls.delivery_role.id})
        cls.tai = phone_person(cls.env, "Vo Van Tai", "tai.vo", None, DELIVERY_PERMISSIONS)
        cls.tai.role_ids = [Command.set(persisted_ids(cls.delivery_role))]
        cls.request.action_confirm()

    def as_tai(self, records):
        return records.with_user(self.tai.user_id)

    def enter_receipt(self, count, condition, condition_note=False):
        """Enter the receipt of the sample: its physical samples, in bottles once counted, and its condition."""
        sample = self.as_tai(self.sample)
        packaging = self.env.ref("sol_laboratory.packaging_type_bottle") if count else False
        sample.write(
            {
                "received_count": count,
                "packaging_type_id": packaging and packaging.id,
                "condition": condition,
                "condition_note": condition_note,
            }
        )
        return sample

    def queued_testing_tasks(self, sample):
        return self.env[MODEL_TASK].search(
            [
                ("type_id.code", "=", SAMPLE_TEST_CODE),
                ("document_model", "=", MODEL_SAMPLE_TEST),
                ("document_id", "in", sample.test_ids.ids),
            ]
        )

    def collection_tasks(self, sample):
        return self.env[MODEL_TASK].search(
            [
                ("type_id", "=", self.collection_type.id),
                ("document_model", "=", MODEL_SAMPLE),
                ("document_id", "=", sample.id),
            ]
        )

    def scanned_by_chemistry(self, sample):
        """Chemistry scans the sample's label in Scan Label, which queues its testing tasks there."""
        chemist = phone_person(self.env, "Nguyen Van An", "an.chemistry", self.department, SCANNER_PERMISSIONS)
        self.env[MODEL_SAMPLE_SCAN].with_user(chemist.user_id).create({"code": sample.code}).action_confirm()

    def assertRefused(self, message, action, *args):
        with self.assertRaises(UserError) as refusal:
            action(*args)
        self.assertEqual(refusal.exception.args[0], message)

    def test_a_good_sample_is_received_with_its_receiver_and_an_audit_entry_and_queued_in_chemistry(self):
        sample = self.enter_receipt(1, "good")

        sample.action_receive_entered()

        self.assertEqual(sample.status, "received")
        self.assertEqual(sample.received_by_id, self.tai)
        self.assertTrue(sample.received_at)
        self.assertEqual(self.request.status, "sample_received")
        self.assertFalse(self.sample.handover_ids)
        self.hand_over(sample)
        self.scanned_by_chemistry(sample)
        tasks = self.queued_testing_tasks(sample)
        self.assertEqual(len(tasks), len(sample.test_ids))
        self.assertEqual(tasks.mapped("status"), ["open"])
        self.assertEqual(tasks.department_id, self.department)
        entries = self.entries(sample, "edit").filtered(lambda entry: entry.user_id == self.tai.user_id)
        changes = {}
        for entry in entries:
            changes.update(self.changes(entry))
        self.assertEqual(changes["status"], ("expected", "received"))
        self.assertIn("received_at", changes)
        self.assertIn("received_by_id", changes)

    def test_receiving_a_sample_without_its_condition_is_refused(self):
        sample = self.enter_receipt(1, False)

        self.assertRefused(
            f"Enter the number of physical samples received, their packaging and the condition of {sample.code}.",
            sample.action_receive_entered,
        )
        self.assertEqual(sample.status, "expected")
        self.assertFalse(sample.received_at)

    def test_receiving_a_sample_without_its_count_and_packaging_is_refused(self):
        sample = self.enter_receipt(False, "good")

        self.assertRefused(
            f"Enter the number of physical samples received, their packaging and the condition of {sample.code}.",
            sample.action_receive_entered,
        )
        self.assertEqual(sample.status, "expected")
        self.assertFalse(sample.received_at)

    def test_a_sample_already_received_cannot_be_received_again(self):
        sample = self.enter_receipt(1, "good")
        sample.action_receive_entered()
        received = (sample.received_at, sample.received_by_id)

        self.assertRefused("Only an expected sample can be received.", sample.action_receive_entered)
        self.assertEqual((sample.received_at, sample.received_by_id), received)
        self.assertEqual(sample.status, "received")

    def test_a_sample_of_a_draft_request_is_neither_received_rejected_nor_held_and_offers_no_receipt(self):
        request = self.create_request()
        sample = self.as_tai(request.sample_ids)
        refusal = f"The samples of test request {request.code} are received once it is confirmed."
        self.assertEqual(sample.receipt_notice, refusal)

        for condition, note in (("good", False), ("unusable", "The bottle leaked"), ("insufficient", False)):
            with self.subTest(condition=condition):
                sample.write(
                    {
                        "received_count": 1,
                        "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id,
                        "condition": condition,
                        "condition_note": note,
                    }
                )

                self.assertRefused(refusal, sample.action_receive_entered)
                self.assertEqual(sample.status, "expected")
                self.assertFalse(sample.received_at)
                self.assertEqual(request.status, "draft")

        arch = sample.get_view(view_type="form")["arch"]
        for button in etree.fromstring(arch).iterfind(".//header/button"):
            if button.get("name") in ("action_receive_entered", "action_open_receive_more"):
                self.assertIn("receipt_notice or ", button.get("invisible", ""))
        request.action_confirm()
        self.assertFalse(sample.receipt_notice)

    def test_more_sample_of_a_draft_request_is_not_received(self):
        request = self.create_request()
        request.sample_ids.write(
            {
                "status": "on_hold",
                "condition": "insufficient",
                "received_count": 1,
                "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id,
            }
        )
        sample = self.as_tai(request.sample_ids)
        sample.write(
            {"received_count": 1, "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id}
        )

        self.assertRefused(
            f"The samples of test request {request.code} are received once it is confirmed.",
            sample.action_receive_more_entered,
        )
        self.assertEqual(sample.status, "on_hold")

    def test_samples_of_a_draft_request_do_not_arrive_and_its_handover_record_is_not_signed(self):
        request = self.create_request()
        record = self.handover_record(request)
        notice = f"Handover record {record.code} is signed once test request {request.code} is confirmed."
        self.assertEqual(record.signing_notice, notice)

        refused = self.sign_on_phone(record)

        self.assertApiRefused(ACTION_REFUSED, refused)
        self.assertEqual(refused.json()["error"]["message"], notice)
        self.assertEqual(record.status, "draft")
        self.assertRefused(notice, record.with_user(self.tai.user_id).action_open_customer_signing)
        record.write({"status": "signed"})
        request.sample_ids.write({"status": "collecting"})
        self.assertRefused(
            f"The samples of test request {request.code} are received once it is confirmed.",
            self.env[MODEL_SAMPLE].with_user(self.tai.user_id)._receive_on_arrival,
            record.sample_ids,
        )
        self.assertEqual(request.sample_ids.status, "collecting")

    def handover_record(self, request=None, lines=True):
        request = request or self.request
        return self.env[MODEL_HANDOVER_RECORD].create(
            {
                "request_id": request.id,
                "handed_over_at": fields.Datetime.now(),
                "handed_over_by_name": "Tran Van Khach",
                "received_by_id": self.tai.id,
                "sample_ids": [
                    Command.create(
                        {
                            "sample_id": request.sample_ids.id,
                            "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id,
                            "condition": "good",
                        }
                    )
                ]
                if lines
                else [],
            }
        )

    def sign_on_phone(self, record):
        self.answered(self.confirm_signing(self.tai))
        body = {
            "signature": base64.b64encode(SIGNATURE).decode(),
            "confirmed": True,
            "preview_token": record._preview_token(),
        }
        return self.on_phone(self.tai, "POST", f"/handover-records/{record.id}/sign", body)

    def test_a_record_of_a_customer_without_an_email_is_signed_on_the_phone_and_not_emailed(self):
        self.customer.email = False
        record = self.handover_record()

        signed = self.answered(self.sign_on_phone(record))

        phone = self.env[MODEL_LABORATORY_DEVICE].search([("client_uid", "=", f"phone-{self.tai.id}")])
        self.assertEqual(signed["status"], "signed")
        self.assertEqual(record.status, "signed")
        self.assertTrue(record.signed_at)
        self.assertEqual(record.signed_device_id, phone)
        self.assertEqual(bytes(record.signature_attachment_id.raw), SIGNATURE)
        self.assertEqual(record.attachment_id.name, f"{record.code}.pdf")
        self.assertTrue(record.attachment_id.raw)
        mails = self.env["mail.mail"].search([("model", "=", MODEL_HANDOVER_RECORD), ("res_id", "=", record.id)])
        self.assertFalse(mails)
        self.assertFalse(record.sent_at)

    def test_a_record_without_samples_is_not_signed_on_the_phone(self):
        record = self.handover_record(lines=False)

        refused = self.sign_on_phone(record)

        self.assertApiRefused(ACTION_REFUSED, refused)
        self.assertEqual(
            refused.json()["error"]["message"], f"Add the samples to handover record {record.code} before signing it."
        )
        self.assertEqual(record.status, "draft")
        self.assertFalse(record.signed_at)
        self.assertFalse(record.signature_attachment_id)

    def another_sample(self, day=None, **values):
        """Another sample of the request with the values, created on the day when one is given."""
        samples = self.env[MODEL_SAMPLE].with_context(ir_sequence_date=day) if day else self.env[MODEL_SAMPLE]
        return samples.create(
            {
                "request_id": self.request.id,
                "customer_sample_name": "Lavie bottled water 500 mL",
                "sample_type_id": self.sample_type.id,
                **values,
            }
        )

    def test_lab_codes_number_on_to_the_last_day_of_december_and_start_again_on_the_first_of_january(self):
        self.assertEqual(self.another_sample(date(2031, 12, 31)).code, "PTN.31.12.0001")
        self.assertEqual(self.another_sample(date(2031, 12, 31)).code, "PTN.31.12.0002")
        self.assertEqual(self.another_sample(date(2032, 1, 1)).code, "PTN.32.01.0001")

    def test_a_sample_created_with_the_lab_code_of_another_is_refused(self):
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), self.cr.savepoint():
            self.another_sample(code=self.sample.code)

    def held_sample(self):
        """The sample put on hold by Vo Van Tai, who found it insufficient."""
        sample = self.enter_receipt("50 ml", "insufficient")
        sample.action_receive_entered()
        return sample

    def test_the_head_of_department_asks_for_a_held_sample_again_and_one_collection_waits_for_delivery_staff(self):
        head = self.head_of(self.department)
        sample = self.held_sample()

        sample.with_user(head.user_id).action_request_recollection()

        self.assertEqual(sample.status, "on_hold")
        self.assertEqual(sample.recollection_requested_by_id, head)
        self.assertTrue(sample.recollection_requested_at)
        collection = self.collection_tasks(sample)
        self.assertEqual(collection.mapped("name"), [f"Collect {sample.code} again"])
        self.assertEqual(collection.status, "open")
        self.assertFalse(collection.assignee_id)
        self.assertTrue(self.as_tai(collection).in_my_queue)

    def test_collecting_a_held_sample_again_is_asked_for_only_once(self):
        sample = self.held_sample().with_user(self.head_of(self.department).user_id)
        sample.action_request_recollection()
        asked_at = sample.recollection_requested_at

        self.assertRefused(f"Collecting {sample.code} again is already asked for.", sample.action_request_recollection)
        self.assertEqual(sample.recollection_requested_at, asked_at)
        self.assertEqual(len(self.collection_tasks(sample)), 1)

    def test_a_sample_received_in_good_condition_is_not_collected_again(self):
        head = self.head_of(self.department)
        sample = self.enter_receipt("500 ml", "good")
        sample.action_receive_entered()

        self.assertRefused(
            f"Only a sample on hold, or one whose delivery to a subcontractor failed, is collected again: {sample.code}",
            sample.with_user(head.user_id).action_request_recollection,
        )
        self.assertEqual(sample.status, "received")
        self.assertFalse(sample.recollection_requested_at)
        self.assertFalse(self.collection_tasks(sample))

    def test_the_second_department_records_its_receipt_by_scanning_the_label(self):
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        coliforms = self.create_parameter("Coliforms", self.group)
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": coliforms.id, "method_id": self.method.id, "department_id": microbiology.id}
        )
        self.offer(coliforms, self.sample_type, way)
        self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": coliforms.id})
        sample = self.enter_receipt(1, "good")
        sample.action_receive_entered()
        self.hand_over(sample)
        microbiologist = phone_person(self.env, "Tran Thi Binh", "binh.micro", microbiology, SCANNER_PERMISSIONS)

        scan = self.env[MODEL_SAMPLE_SCAN].with_user(microbiologist.user_id).create({"code": sample.code})
        action = scan.action_confirm()

        sample = self.sample
        self.assertEqual(action["params"]["message"], f"Microbiology received {sample.code}.")
        self.assertEqual(sample.handover_ids.department_id, self.department | microbiology)
        handover = sample.handover_ids.filtered(lambda handover: handover.department_id == microbiology)
        self.assertTrue(handover.received_at)
        self.assertEqual(handover.received_by_id, microbiologist)
        self.assertFalse((sample.handover_ids - handover).received_at)
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["next"]["id"], self.env.ref("sol_laboratory.action_medilab_sample_scan").id)
        self.assertEqual(action["params"]["next"]["res_model"], MODEL_SAMPLE_SCAN)

    def test_a_label_scan_needs_the_lab_code(self):
        scans = self.env[MODEL_SAMPLE_SCAN]

        self.assertTrue(scans.fields_get(["code"])["code"]["required"])
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), self.cr.savepoint():
            scans.create({}).flush_recordset()

    def test_more_sample_received_after_collecting_again_closes_the_collection_and_is_queued_in_chemistry(self):
        head = self.head_of(self.department)
        sample = self.enter_receipt(1, "insufficient")
        sample.action_receive_entered()
        sample.with_user(head.user_id).action_request_recollection()
        code, tests = sample.code, sample.test_ids
        collection = self.collection_tasks(sample)
        self.assertEqual(collection.name, f"Collect {code} again")

        sample.write(
            {"received_count": 1, "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id}
        )
        sample.action_receive_more_entered()

        self.assertEqual(sample.status, "received")
        self.assertEqual(sample.code, code)
        self.assertEqual(sample.test_ids, tests)
        self.assertEqual(collection.status, "done")
        self.hand_over(sample)
        self.scanned_by_chemistry(sample)
        tasks = self.queued_testing_tasks(sample)
        self.assertEqual(len(tasks), len(tests))
        self.assertEqual(tasks.mapped("status"), ["open"])
        self.assertEqual(tasks.department_id, self.department)

    def tomorrow_at(self, hour, minute=0):
        """Tomorrow at the laboratory's time of day, as UTC."""
        return datetime.combine(fields.Date.today() + timedelta(days=1), time(hour, minute)) - timedelta(hours=7)

    def collection(self, name, start, assignee=None):
        """A collection task of an hour from the start, open in the queue of sample delivery staff or assigned."""
        return (
            self.env[MODEL_TASK]
            .sudo()
            .create(
                {
                    "type_id": self.collection_type.id,
                    "name": name,
                    "planned_start": start,
                    "planned_end": start + timedelta(hours=1) if start else False,
                    "document_model": MODEL_SAMPLE,
                    "document_id": self.sample.id,
                    **({"assignee_id": assignee.id} if assignee else {}),
                }
            )
        )

    def assertClaimedByTai(self, task):
        task = self.as_tai(task)
        task.invalidate_recordset(["in_my_queue"])
        self.assertEqual(task.status, "assigned")
        self.assertEqual(task.assignee_id, self.tai)
        self.assertEqual(task.assigned_by_id, self.tai)
        self.assertFalse(task.in_my_queue)
        self.assertIn(task, self.as_tai(self.env[MODEL_TASK]).search([("is_mine", "=", True)]))
        self.assertNotIn(task, self.as_tai(self.env[MODEL_TASK]).search([("in_my_queue", "=", True)]))

    def assertCalendarEventOfTai(self, task):
        event = self.env["calendar.event"].search([("medilab_task_id", "=", task.id)])
        self.assertEqual(len(event), 1)
        self.assertEqual(event.start, task.planned_start)
        self.assertEqual(event.user_id, self.tai.user_id)
        self.assertIn(self.tai.user_id.partner_id, event.partner_ids)

    def assertTooClose(self, task, other):
        message = (
            f"Vo Van Tai already collects {other.name} at "
            f"{format_datetime(self.env(user=self.tai.user_id), other.planned_start, dt_format='short')}, "
            f"too close to {task.name} to travel between them."
        )
        with self.assertRaises(ValidationError) as refusal:
            self.as_tai(task).action_claim()
        self.assertEqual(refusal.exception.args[0], message)
        self.assertEqual(task.status, "open")
        self.assertFalse(task.assignee_id)

    def test_staff_claim_a_collection_from_their_queue_and_it_goes_on_their_calendar(self):
        task = self.collection("Collect at An Phu", self.tomorrow_at(9))
        self.assertTrue(self.as_tai(task).in_my_queue)

        self.as_tai(task).action_claim()

        self.assertClaimedByTai(task)
        self.assertCalendarEventOfTai(task)

    def test_a_collection_of_a_queue_the_person_is_not_in_cannot_be_claimed(self):
        task = self.collection("Collect at An Phu", self.tomorrow_at(9))
        outsider = self.env[MODEL_PERSON].create({"name": "Nguyen Van An", "login": "an.outsider"})

        self.assertRefused(
            f"{task.name} waits in a queue you do not belong to.", task.with_user(outsider.user_id).action_claim
        )
        self.assertEqual(task.status, "open")
        self.assertFalse(task.assignee_id)

    def test_a_collection_starting_59_minutes_after_another_ends_is_refused(self):
        first = self.collection("Collection A", self.tomorrow_at(9), assignee=self.tai)
        task = self.collection("Collection B", self.tomorrow_at(10, 59))

        self.assertTooClose(task, first)

    def test_a_collection_starting_the_travel_buffer_after_another_ends_is_claimed(self):
        self.collection("Collection A", self.tomorrow_at(9), assignee=self.tai)
        task = self.collection("Collection B", self.tomorrow_at(11))

        self.as_tai(task).action_claim()

        self.assertClaimedByTai(task)
        self.assertCalendarEventOfTai(task)

    def test_a_collection_overlapping_another_is_refused(self):
        first = self.collection("Collection A", self.tomorrow_at(9), assignee=self.tai)
        task = self.collection("Collection B", self.tomorrow_at(9, 30))

        self.assertTooClose(task, first)

    def test_a_collection_without_a_planned_start_is_claimed_beside_another(self):
        self.collection("Collection A", self.tomorrow_at(9), assignee=self.tai)
        task = self.collection("Collection B", False)

        self.as_tai(task).action_claim()

        self.assertClaimedByTai(task)
