from odoo.tests import tagged

from .mobile_phones import PhoneCalls, phone_person
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
)

# What sample delivery staff may do in the central store, as the demo staff may.
STAFF_PERMISSIONS = (
    "test_request_read_all",
    "sample_read_all",
    "sample_handover_read_all",
    "sample_handover_create_all",
    "sample_handover_edit_all",
)
# What a person of a department that receives samples may do, as the demo head of department may.
SCANNER_PERMISSIONS = ("sample_read_all", "sample_handover_read_own_department", "sample_handover_edit_own_department")


@tagged("post_install", "-at_install")
class TestMedilabMobileDepartmentHandover(PhoneCalls, RequestCase):
    """Handing samples over to a department on Medilab Mobile: sample delivery staff scan the labels of received
    samples, choose a department that tests them and confirm; each handover delivers until the department scans."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.other = cls.create_request().sample_ids
        cls.other.request_id.action_confirm()
        administrator = cls.env.ref("sol_laboratory.person_administrator").user_id
        (cls.sample | cls.other).with_user(administrator).action_receive(
            2, cls.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )
        cls.staff = phone_person(cls.env, "Vo Van Tai", "tai.mobile", None, STAFF_PERMISSIONS)
        cls.reader = phone_person(cls.env, "Pham Van Doc", "doc.mobile", None, ("sample_read_all",))
        cls.pharmacy = cls.env[MODEL_DEPARTMENT].create({"name": "Pharmacy"})

    def hand_over(self, person, samples, department):
        body = {"sample_ids": samples.ids, "department_id": department.id}
        return self.on_phone(person, "POST", "/sample-handovers", body)

    def hand_over_labels(self, codes, department):
        body = {"codes": codes, "department_id": department.id}
        return self.on_phone(self.staff, "POST", "/sample-handovers", body)

    def split(self):
        """Add coliforms, tested by microbiology, to the sample and print its label, which splits it into a portion of
        the case's department and one of microbiology. Gives microbiology and the two portions."""
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        coliforms = self.create_parameter("Coliforms", self.group)
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": coliforms.id, "method_id": self.method.id, "department_id": microbiology.id}
        )
        self.offer(coliforms, self.sample_type, way)
        self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": coliforms.id})
        self.sample._mark_labels_printed()
        lead, microbiology_portion = self.sample.portion_ids.sorted(
            lambda portion: portion.department_id != self.department
        )
        return microbiology, lead, microbiology_portion

    def test_staff_scan_two_labelled_samples_and_hand_them_over_to_a_department(self):
        (self.sample | self.other)._mark_labels_printed()
        looked_up = self.answered(self.on_phone(self.staff, "GET", f"/samples/lookup?code={self.sample.code}"))
        me = self.answered(self.on_phone(self.staff, "GET", "/me"))

        handed = self.answered(self.hand_over(self.staff, self.sample | self.other, self.department))

        self.assertTrue(me["can"]["hand_over_samples"])
        self.assertTrue(looked_up["label_printed"])
        self.assertEqual(looked_up["handover_departments"], [{"id": self.department.id, "name": self.department.name}])
        self.assertEqual([sample["id"] for sample in handed["samples"]], (self.sample | self.other).ids)
        self.assertEqual((self.sample | self.other).handover_ids.mapped("status"), ["delivering", "delivering"])
        self.assertEqual(handed["samples"][0]["handover_departments"], [])

    def test_an_unlabelled_sample_or_a_department_that_tests_none_of_it_is_refused(self):
        self.sample._mark_labels_printed()

        unlabelled = self.hand_over(self.staff, self.sample | self.other, self.department)
        elsewhere = self.hand_over(self.staff, self.sample, self.pharmacy)

        self.assertApiRefused(ACTION_REFUSED, unlabelled)
        self.assertApiRefused(ACTION_REFUSED, elsewhere)
        self.assertFalse((self.sample | self.other).handover_ids)

    def test_a_person_who_may_not_hand_samples_over_is_refused_and_offered_no_department(self):
        self.sample._mark_labels_printed()

        looked_up = self.answered(self.on_phone(self.reader, "GET", f"/samples/{self.sample.id}"))
        refused = self.hand_over(self.reader, self.sample, self.department)

        self.assertEqual(looked_up["handover_departments"], [])
        self.assertApiRefused(PERMISSION_DENIED, refused)
        self.assertFalse(self.sample.handover_ids)

    def test_a_portion_label_gives_its_portion_and_only_its_department(self):
        microbiology, lead, _coliforms = self.split()

        by_portion = self.answered(self.on_phone(self.staff, "GET", f"/samples/lookup?code={lead.code}"))
        by_sample = self.answered(self.on_phone(self.staff, "GET", f"/samples/lookup?code={self.sample.code}"))
        by_id = self.answered(self.on_phone(self.staff, "GET", f"/samples/{self.sample.id}"))

        chemistry = {"id": self.department.id, "name": self.department.name}
        self.assertEqual(by_portion["id"], self.sample.id)
        self.assertEqual(
            by_portion["portion"],
            {"code": lead.code, "department": chemistry, "tests": [self.parameter.display_name], "own": False},
        )
        self.assertEqual(by_portion["handover_departments"], [chemistry])
        self.assertEqual((by_sample["portion"], by_id["portion"]), (None, None))
        self.assertEqual(
            by_sample["handover_departments"], [chemistry, {"id": microbiology.id, "name": microbiology.name}]
        )

    def test_staff_hand_over_by_the_codes_of_the_scanned_labels(self):
        self.other._mark_labels_printed()
        _microbiology, lead, _coliforms = self.split()

        handed = self.answered(self.hand_over_labels([lead.code, self.sample.code, self.other.code], self.department))
        looked_up = self.answered(self.on_phone(self.staff, "GET", f"/samples/lookup?code={lead.code}"))

        self.assertEqual([sample["id"] for sample in handed["samples"]], (self.sample | self.other).ids)
        self.assertEqual((self.sample | self.other).handover_ids.department_id, self.department)
        self.assertEqual(len(self.sample.handover_ids), 1)
        self.assertEqual(looked_up["handover_departments"], [])

    def test_a_portion_of_another_department_or_an_unknown_code_hands_nothing_over(self):
        self.other._mark_labels_printed()
        microbiology, _lead, coliforms = self.split()

        elsewhere = self.hand_over_labels([self.other.code, coliforms.code], self.department)
        unknown = self.hand_over_labels([self.other.code, "PTN.00.00.0000"], self.department)
        both = self.on_phone(
            self.staff,
            "POST",
            "/sample-handovers",
            {"sample_ids": self.other.ids, "codes": [self.other.code], "department_id": self.department.id},
        )

        self.assertApiRefused(ACTION_REFUSED, elsewhere)
        self.assertIn(f"{coliforms.code} is the portion of {microbiology.name}.", elsewhere.json()["error"]["message"])
        self.assertApiRefused(ACTION_REFUSED, unknown)
        self.assertApiRefused(INVALID_REQUEST, both)
        self.assertFalse((self.sample | self.other).handover_ids)

    def test_a_department_records_its_receipt_only_by_its_own_portion(self):
        microbiology, lead, coliforms = self.split()
        self.env[MODEL_SAMPLE_HANDOVER].hand_over(self.sample.ids, self.department.id)
        chemist = phone_person(self.env, "Le Thi Hoa", "hoa.mobile", self.department, SCANNER_PERMISSIONS)

        elsewhere = self.answered(self.on_phone(chemist, "GET", f"/samples/lookup?code={coliforms.code}"))
        refused = self.on_phone(chemist, "POST", "/samples/receive", {"code": coliforms.code})
        own = self.answered(self.on_phone(chemist, "GET", f"/samples/lookup?code={lead.code}"))

        self.assertEqual(elsewhere["portion"]["department"], {"id": microbiology.id, "name": microbiology.name})
        self.assertFalse(elsewhere["portion"]["own"])
        self.assertFalse(elsewhere["handover"]["can_receive"])
        self.assertApiRefused(ACTION_REFUSED, refused)
        self.assertIn(f"{coliforms.code} is the portion of {microbiology.name}.", refused.json()["error"]["message"])
        self.assertFalse(self.sample.handover_ids.received_at)
        self.assertTrue(own["portion"]["own"])
        self.assertTrue(own["handover"]["can_receive"])

        received = self.answered(self.on_phone(chemist, "POST", "/samples/receive", {"code": lead.code}))

        self.assertEqual(received["portion"]["code"], lead.code)
        self.assertTrue(received["handover"]["received_at"])
        self.assertEqual(self.sample.handover_ids.status, "received")
