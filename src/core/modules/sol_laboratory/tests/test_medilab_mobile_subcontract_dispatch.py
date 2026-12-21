from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST, NOT_FOUND
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH, MODEL_TASK

REASON = "The cold box lost its cooling on the way; the samples came back to the laboratory."
TRACKING = "VTP 8402 1157 2210"


@tagged("post_install", "-at_install")
class TestMedilabMobileSubcontractDispatch(DispatchCase, PhoneCalls):
    """Subcontract dispatches on Medilab Mobile: Vo Thi Giang carries the lead test's dispatch to Northern and hands it
    over or records that its delivery failed; the head of the department sees it without Hand Over, and Bui Van Tam,
    who also holds the sample delivery staff role, does not see a dispatch he does not carry."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.northern_way.turnaround_days = 6
        cls.other_courier = cls.create_person("Bui Van Tam", login="tam.bui", roles=cls.delivery_role)
        for person in (cls.courier, cls.other_courier, cls.head, cls.tester):
            person.user_id.password = PASSWORD

    def draft(self):
        dispatch = self.as_person(self.outsource(), self.head)
        dispatch.courier_id = self.courier
        return dispatch

    def dispatch_path(self, dispatch, action=""):
        return f"/subcontract-dispatches/{dispatch.id}{action}"

    def read(self, person, dispatch):
        return self.answered(self.on_phone(person, "GET", self.dispatch_path(dispatch)))

    def test_the_courier_reads_the_draft_with_hand_over_and_the_head_without_it(self):
        dispatch = self.draft()
        dispatch.note = "Keep the samples cold."

        carried = self.read(self.courier, dispatch)
        seen = self.read(self.head, dispatch)

        self.assertEqual(carried["code"], dispatch.code)
        self.assertEqual((carried["status"], carried["status_label"]), ("draft", "Draft"))
        self.assertEqual(carried["subcontractor"]["name"], "Northern Testing Laboratory")
        self.assertEqual((carried["courier"], carried["carried_by_me"]), ("Vo Thi Giang", True))
        self.assertIsNone(carried["sent_date"])
        self.assertEqual(carried["note"], "Keep the samples cold.")
        self.assertEqual(carried["hand_over_refusal"], "")
        self.assertEqual(carried["actions"], {"hand_over": True, "report_failure": False})
        # The courier reads no sample tests; the head reads the dispatch's sample with its test.
        self.assertEqual(carried["samples"], [])
        self.assertEqual([sample["code"] for sample in seen["samples"]], [self.sample.code])
        self.assertEqual([test["id"] for test in seen["samples"][0]["tests"]], [self.test.id])
        self.assertEqual(seen["samples"][0]["tests"][0]["status"], "outsourced")
        self.assertFalse(seen["carried_by_me"])
        self.assertEqual(seen["hand_over_refusal"], "")
        self.assertEqual(seen["actions"], {"hand_over": False, "report_failure": False})

    def test_people_who_do_not_read_the_dispatch_find_nothing(self):
        dispatch = self.draft()

        for person in (self.other_courier, self.tester):
            self.assertApiRefused(NOT_FOUND, self.on_phone(person, "GET", self.dispatch_path(dispatch)))
            self.assertApiRefused(NOT_FOUND, self.on_phone(person, "POST", self.dispatch_path(dispatch, "/hand-over")))
        self.env.invalidate_all()
        self.assertEqual(dispatch.status, "draft")

    def test_the_carry_task_and_the_document_open_the_dispatch_screen(self):
        dispatch = self.draft()
        task = self.env[MODEL_TASK].search(
            [("document_model", "=", MODEL_SUBCONTRACT_DISPATCH), ("document_id", "=", dispatch.id)]
        )

        listed = self.answered(self.on_phone(self.courier, "GET", f"/tasks/{task.id}"))
        document = self.answered(
            self.on_phone(self.courier, "GET", f"/documents/{MODEL_SUBCONTRACT_DISPATCH}/{dispatch.id}")
        )

        self.assertEqual(
            listed["document"],
            {
                "model": MODEL_SUBCONTRACT_DISPATCH,
                "id": dispatch.id,
                "code": dispatch.code,
                "screen": "subcontract_dispatch",
            },
        )
        self.assertEqual(document["screen"], "subcontract_dispatch")

    def test_a_draft_that_cannot_be_sent_yet_says_why_and_offers_no_hand_over(self):
        self.northern_way.turnaround_days = 0
        dispatch = self.draft()
        dispatch.expected_date = False

        carried = self.read(self.courier, dispatch)

        self.assertIn("expected back", carried["hand_over_refusal"])
        self.assertFalse(carried["actions"]["hand_over"])
        self.assertApiRefused(
            ACTION_REFUSED, self.on_phone(self.courier, "POST", self.dispatch_path(dispatch, "/hand-over"))
        )

    def test_the_courier_hands_the_dispatch_to_a_delivery_service_and_a_repeat_answers_it_as_it_is(self):
        dispatch = self.draft()
        path = self.dispatch_path(dispatch, "/hand-over")

        self.assertApiRefused(
            ACTION_REFUSED, self.on_phone(self.courier, "POST", path, {"delivery_service": "Viettel Post"})
        )
        self.assertApiRefused(ACTION_REFUSED, self.on_phone(self.head, "POST", path))
        self.assertApiRefused(INVALID_REQUEST, self.on_phone(self.courier, "POST", path, {"carrier": "Viettel Post"}))
        self.env.invalidate_all()
        self.assertEqual((dispatch.status, dispatch.delivery_service), ("draft", False))

        sent = self.answered(
            self.on_phone(
                self.courier, "POST", path, {"delivery_service": "Viettel Post", "tracking_number": f" {TRACKING} "}
            )
        )
        again = self.answered(self.on_phone(self.courier, "POST", path, {"delivery_service": "Other"}))

        self.assertEqual(
            (sent["status"], sent["delivery_service"], sent["tracking_number"]), ("sent", "Viettel Post", TRACKING)
        )
        self.assertTrue(sent["sent_date"])
        self.assertTrue(sent["expected_date"])
        self.assertEqual(sent["actions"], {"hand_over": False, "report_failure": True})
        self.assertEqual(again, sent)
        self.env.invalidate_all()
        self.assertEqual((dispatch.status, dispatch.delivery_service), ("sent", "Viettel Post"))

    def test_the_courier_takes_the_dispatch_without_a_body(self):
        dispatch = self.draft()

        sent = self.answered(self.on_phone(self.courier, "POST", self.dispatch_path(dispatch, "/hand-over")))

        self.assertEqual((sent["status"], sent["delivery_service"], sent["courier"]), ("sent", "", "Vo Thi Giang"))

    def test_a_failed_delivery_cancels_the_sent_dispatch_with_its_reason_once(self):
        dispatch = self.draft()
        self.on_phone(self.courier, "POST", self.dispatch_path(dispatch, "/hand-over"))
        path = self.dispatch_path(dispatch, "/delivery-failed")

        self.assertApiRefused(INVALID_REQUEST, self.on_phone(self.courier, "POST", path, {}))
        self.assertApiRefused(ACTION_REFUSED, self.on_phone(self.courier, "POST", path, {"reason": "  "}))
        self.env.invalidate_all()
        self.assertEqual(dispatch.status, "sent")

        failed = self.answered(self.on_phone(self.courier, "POST", path, {"reason": REASON}))
        again = self.answered(self.on_phone(self.courier, "POST", path, {"reason": "Another reason"}))
        by_head = self.answered(self.on_phone(self.head, "POST", path, {"reason": "Another reason"}))

        self.assertEqual((failed["status"], failed["failure_reason"]), ("cancelled", REASON))
        self.assertEqual(failed["actions"], {"hand_over": False, "report_failure": False})
        self.assertEqual(again, failed)
        self.assertEqual(by_head["failure_reason"], REASON)
        self.env.invalidate_all()
        self.assertEqual(self.test.status, "outsourced")

    def test_a_failed_delivery_of_a_draft_is_refused(self):
        dispatch = self.draft()

        refused = self.on_phone(
            self.courier, "POST", self.dispatch_path(dispatch, "/delivery-failed"), {"reason": REASON}
        )

        self.assertApiRefused(ACTION_REFUSED, refused)
        self.env.invalidate_all()
        self.assertEqual(dispatch.status, "draft")
