from odoo.fields import Command
from odoo.tests import tagged

from .json_rpc_case import JsonRpcCase
from .mobile_phones import phone_person
from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, sign_shown
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_ROLE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE, SAMPLE_TEST_CODE

USER_ERROR = "odoo.exceptions.UserError"
ACCESS_ERROR = "odoo.exceptions.AccessError"
# What sample delivery staff may do: confirm test requests, record the receipt of samples and edit handover records.
STAFF_PERMISSIONS = (
    "test_request_read_all",
    "test_request_edit_all",
    "customer_read_all",
    "sample_read_all",
    "sample_test_read_all",
    "sample_handover_create_all",
    "handover_record_read_all",
    "handover_record_edit_all",
    "handover_record_sample_read_all",
)
# What a tester may read: samples and their tests, never the test request.
TESTER_PERMISSIONS = ("sample_read_all", "sample_test_read_all")


@tagged("post_install", "-at_install")
class TestApiWf02(JsonRpcCase, RequestCase):
    """WF-02 API cases: test requests, samples and handover records called over HTTP as each role. The sample delivery
    staff Vo Van Tai receives the sample of a confirmed request; Nguyen Van An is a tester of the department that tests
    it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = phone_person(cls.env, "Vo Van Tai", "tai.api", None, STAFF_PERMISSIONS)
        cls.tester = phone_person(cls.env, "Nguyen Van An", "an.api", cls.department, TESTER_PERMISSIONS)
        cls.request.action_confirm()

    @property
    def bottle(self):
        return self.env.ref("sol_laboratory.packaging_type_bottle")

    def held_sample(self):
        """The sample put on hold by staff who found it insufficient."""
        self.sample.with_user(self.staff.user_id).action_receive(1, self.bottle, "insufficient")
        return self.sample

    def tasks(self, type_code, model, ids):
        return self.env[MODEL_TASK].search(
            [("type_id.code", "=", type_code), ("document_model", "=", model), ("document_id", "in", ids)]
        )

    def test_staff_receive_a_sample_in_good_condition_with_its_amount_and_storage(self):
        self.sign_in(self.staff.user_id)

        self.call(MODEL_SAMPLE, "action_receive", [self.sample.ids, 2, self.bottle.id, "good", False, "Fridge 2"])

        self.assertEqual(self.sample.status, "received")
        self.assertEqual(
            (self.sample.received_count, self.sample.packaging_type_id, self.sample.storage_location),
            (2, self.bottle, "Fridge 2"),
        )
        self.assertEqual(self.sample.received_by_id, self.staff)
        self.assertTrue(self.sample.received_at)

    def test_the_first_sample_received_moves_its_test_request_to_sample_received(self):
        self.sample.with_user(self.staff.user_id).write(
            {"received_count": 1, "packaging_type_id": self.bottle.id, "condition": "good"}
        )
        self.assertEqual(self.request.status, "confirmed")
        self.sign_in(self.staff.user_id)

        self.call(MODEL_SAMPLE, "action_receive_entered", [self.sample.ids])

        self.assertEqual(self.request.status, "sample_received")

    def test_an_insufficient_sample_goes_on_hold_and_is_not_received(self):
        self.sign_in(self.staff.user_id)

        self.call(
            MODEL_SAMPLE,
            "action_receive",
            [self.sample.ids, 1, self.bottle.id, "insufficient", "Below the minimum amount."],
        )

        self.assertEqual(self.sample.status, "on_hold")
        self.assertFalse(self.sample.received_at)
        self.assertEqual(self.request.status, "confirmed")

    def test_more_of_a_sample_on_hold_receives_it(self):
        sample = self.held_sample()
        self.sign_in(self.staff.user_id)

        self.call(MODEL_SAMPLE, "action_receive_more", [sample.ids, 2, self.bottle.id, "Fridge 2"])

        self.assertEqual(sample.status, "received")
        self.assertEqual(
            (sample.received_count, sample.packaging_type_id, sample.storage_location), (2, self.bottle, "Fridge 2")
        )
        self.assertEqual(sample.received_by_id, self.staff)
        self.assertEqual(self.request.status, "sample_received")

    def test_an_unusable_sample_is_rejected_with_its_condition_note_and_gets_no_testing_task(self):
        self.sign_in(self.staff.user_id)

        self.call(
            MODEL_SAMPLE, "action_receive", [self.sample.ids, 1, self.bottle.id, "unusable", "The bottle cracked."]
        )

        self.assertEqual((self.sample.status, self.sample.condition_note), ("rejected", "The bottle cracked."))
        self.assertFalse(self.sample.received_at)
        self.assertEqual(self.request.status, "confirmed")
        self.assertFalse(self.tasks(SAMPLE_TEST_CODE, MODEL_SAMPLE_TEST, self.sample.test_ids.ids))

    def test_a_sample_of_a_draft_test_request_cannot_be_received(self):
        request = self.create_request()
        sample = request.sample_ids
        self.sign_in(self.staff.user_id)

        refusal = self.refusal(MODEL_SAMPLE, "action_receive", [sample.ids, 1, self.bottle.id, "good"])

        self.assertEqual(
            refusal, (USER_ERROR, f"The samples of test request {request.code} are received once it is confirmed.")
        )
        self.assertEqual(sample.status, "expected")
        self.assertFalse(sample.received_at)
        self.assertEqual(request.status, "draft")

    def test_a_test_request_without_a_sample_cannot_be_confirmed(self):
        request = self.env[MODEL_TEST_REQUEST].create({"customer_id": self.customer.id})
        self.sign_in(self.staff.user_id)

        refusal = self.refusal(MODEL_TEST_REQUEST, "action_confirm", [request.ids])

        self.assertEqual(
            refusal,
            (USER_ERROR, f"Test request {request.code} needs at least one sample before it can be confirmed."),
        )
        self.assertEqual(request.status, "draft")

    def test_a_test_request_whose_sample_has_no_parameter_cannot_be_confirmed(self):
        request = self.env[MODEL_TEST_REQUEST].create(
            {
                "customer_id": self.customer.id,
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": "Unlabelled bottle",
                            "sample_type_id": self.sample_type.id,
                            "physical_state": "liquid",
                        }
                    )
                ],
            }
        )
        message = (
            f"Add at least one parameter to {request.sample_ids.code} before confirming test request {request.code}."
        )
        self.sign_in(self.staff.user_id)

        refusal = self.refusal(MODEL_TEST_REQUEST, "action_confirm", [request.ids])

        self.assertEqual(refusal, (USER_ERROR, message))
        self.assertEqual(request.status, "draft")

    def test_a_tester_reads_the_lab_code_of_a_sample_and_is_refused_the_customers_name_for_it(self):
        self.sign_in(self.tester.user_id)

        [sample] = self.call(MODEL_SAMPLE, "read", [self.sample.ids, ["code"]])
        name, message = self.refusal(MODEL_SAMPLE, "read", [self.sample.ids, ["customer_sample_name"]])

        self.assertEqual(sample["code"], self.sample.code)
        self.assertEqual(name, ACCESS_ERROR)
        self.assertIn("customer_sample_name", message)

    def test_a_signed_handover_record_cannot_be_changed(self):
        record = sign_shown(self.handover_for(self.sample), SIGNATURE_PNG)
        self.sign_in(self.staff.user_id)

        refusal = self.refusal(MODEL_HANDOVER_RECORD, "write", [record.ids, {"handed_over_by_name": "Someone else"}])

        self.assertEqual(
            refusal, (USER_ERROR, "A signed handover record cannot be changed. Create a new record instead.")
        )
        self.assertEqual((record.status, record.handed_over_by_name), ("signed", "Tran Van Khach"))

    def test_a_tester_who_is_not_the_head_of_the_department_cannot_ask_to_collect_a_sample_again(self):
        delivery_role = self.env[MODEL_ROLE].create({"code": "sample_delivery", "name": "Sample delivery staff"})
        self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1).write(
            {"route": "role", "role_id": delivery_role.id}
        )
        sample = self.held_sample()
        self.sign_in(self.tester.user_id)

        refusal = self.refusal(MODEL_SAMPLE, "action_request_recollection", [sample.ids])

        self.assertEqual(
            refusal,
            (USER_ERROR, f"Only the head of a department that tests {sample.code} asks for it to be collected again."),
        )
        self.assertEqual(sample.status, "on_hold")
        self.assertFalse(sample.recollection_requested_at)
        self.assertFalse(self.tasks(SAMPLE_COLLECTION_CODE, MODEL_SAMPLE, sample.ids))
