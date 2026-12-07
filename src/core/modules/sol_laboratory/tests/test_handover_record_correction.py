from odoo.exceptions import UserError
from odoo.tests import tagged

from .mobile_phones import phone_person
from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, make_ready, sign_shown
from .test_medilab_mobile_collection import STAFF_PERMISSIONS
from odoo.addons.sol_laboratory.constants.models import MODEL_EXPECTED_SAMPLING, MODEL_HANDOVER_RECORD, MODEL_TASK


def held(record):
    """What the record's only line holds of its sample."""
    line = record.sample_ids
    return (
        line.sample_id,
        line.physical_state,
        line.packaging_type_id,
        line.condition,
        line.condition_note,
        line.actual_count,
    )


@tagged("post_install", "-at_install")
class TestHandoverRecordCorrection(RequestCase):
    """Sample delivery staff correct the handover record the customer signed at the site while the trip's samples have
    not arrived: a new record lists the same samples with what the signed one holds and, once the customer signs it,
    replaces it for them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.staff = make_ready(phone_person(cls.env, "Le Thi Lan", "lan.correct", None, STAFF_PERMISSIONS))
        cls.colleague = make_ready(phone_person(cls.env, "Tran Van Tai", "tai.correct", None, STAFF_PERMISSIONS))
        cls.task = cls.env[MODEL_TASK].create(
            {
                "type_id": cls.env.ref("sol_laboratory.task_type_sample_collection").id,
                "name": "Collect the bottled water",
                "assignee_id": cls.staff.id,
                "document_model": cls.request._name,
                "document_id": cls.request.id,
            }
        )

    def signed_trip(self, **values):
        """Start the trip, record the sample at the site with the values given and have the customer sign the record."""
        self.task.with_user(self.staff.user_id).action_start()
        record = self.task._trip_record().with_user(self.staff.user_id)
        record.sample_ids.write(
            {
                "physical_state": "solid",
                "actual_count": 2,
                "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_jar").id,
                "condition": "good",
                **values,
            }
        )
        return sign_shown(record, SIGNATURE_PNG)

    def correct(self, record, person=None):
        action = record.with_user((person or self.staff).user_id).action_correct()
        return self.env[MODEL_HANDOVER_RECORD].browse(action["res_id"]).with_user(self.staff.user_id)

    def test_correcting_a_signed_record_creates_a_draft_listing_its_samples_with_what_it_holds(self):
        record = self.signed_trip(condition_note="Cap loose")

        self.assertTrue(record.can_correct)
        correction = self.correct(record)
        again = self.correct(record)

        self.assertEqual(again, correction)
        self.assertEqual((correction.status, correction.corrected_record_id), ("draft", record))
        self.assertEqual(record.correction_ids, correction)
        self.assertEqual(
            (correction.request_id, correction.received_by_id, correction.handed_over_by_name),
            (record.request_id, record.received_by_id, record.handed_over_by_name),
        )
        self.assertEqual(held(correction), held(record))
        # The task opens the draft correction until the customer signs it.
        self.assertEqual(self.task._trip_record(), correction)

    def test_once_signed_the_arrival_receives_what_the_correction_holds_and_the_corrected_record_is_unchanged(self):
        record = self.signed_trip()
        correction = self.correct(record)
        bottle = self.env.ref("sol_laboratory.packaging_type_bottle")
        correction.sample_ids.write(
            {
                "physical_state": "liquid",
                "condition_note": "Two caps",
                "actual_count": 3,
                "packaging_type_id": bottle.id,
            }
        )

        sign_shown(correction, SIGNATURE_PNG)
        self.task.with_user(self.staff.user_id).action_confirm_arrival("Fridge 2")

        self.assertEqual(
            (self.sample.status, self.sample.physical_state, self.sample.condition_note),
            ("received", "liquid", "Two caps"),
        )
        self.assertEqual((self.sample.received_count, self.sample.packaging_type_id), (3, bottle))
        self.assertEqual(
            (record.status, record.sample_ids.physical_state, record.sample_ids.actual_count),
            ("signed", "solid", 2),
        )
        self.assertEqual(self.task.status, "done")
        self.assertEqual(self.task._trip_record(), correction)
        self.assertFalse(record.can_correct)
        self.assertFalse(correction.can_correct)

    def test_a_record_a_signed_correction_replaces_is_not_corrected_again(self):
        record = self.signed_trip()
        correction = sign_shown(self.correct(record), SIGNATURE_PNG)

        self.assertFalse(record.can_correct)
        self.assertTrue(correction.can_correct)
        with self.assertRaises(UserError):
            self.correct(record)

    def test_only_the_staff_member_who_took_the_samples_corrects_a_signed_record_and_never_a_draft(self):
        record = self.signed_trip()
        draft = self.correct(record)

        self.assertFalse(record.with_user(self.colleague.user_id).can_correct)
        with self.assertRaises(UserError):
            self.correct(record, self.colleague)
        self.assertFalse(draft.can_correct)
        with self.assertRaises(UserError):
            self.correct(draft)

    def test_a_correction_expects_what_the_corrected_record_expected_and_replaces_its_count(self):
        for number in (1, 2):
            self.env[MODEL_EXPECTED_SAMPLING].create(
                {"sample_id": self.sample.id, "group_number": number, "container_type": f"PET bottle {number}"}
            )
        record = self.signed_trip(actual_count=1)
        self.assertEqual(self.sample.missing_count, 1)

        correction = self.correct(record)
        self.assertEqual((correction.sample_ids.expected_count, correction.sample_ids.actual_count), (2, 1))
        correction.sample_ids.actual_count = 2
        sign_shown(correction, SIGNATURE_PNG)

        self.assertEqual(self.sample.missing_count, 0)
        self.assertEqual(record.sample_ids.actual_count, 1)

    def test_ending_the_trip_deletes_a_correction_the_customer_did_not_sign(self):
        record = self.signed_trip()
        correction = self.correct(record)
        correction.sample_ids.write({"physical_state": "liquid"})

        self.task.with_user(self.staff.user_id).action_confirm_arrival()

        self.assertFalse(correction.exists())
        self.assertEqual((self.sample.status, self.sample.physical_state), ("received", "solid"))
