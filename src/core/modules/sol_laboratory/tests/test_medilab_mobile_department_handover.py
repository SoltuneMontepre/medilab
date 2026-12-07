from odoo.tests import tagged

from .mobile_phones import PhoneCalls, phone_person
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.laboratory_files import PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT

# What sample delivery staff may do in the central store, as the demo staff may.
STAFF_PERMISSIONS = (
    "test_request_read_all",
    "sample_read_all",
    "sample_handover_read_all",
    "sample_handover_create_all",
    "sample_handover_edit_all",
)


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
