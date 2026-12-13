from odoo.tests import tagged

from .mobile_phones import PhoneCalls, phone_person
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.laboratory_files import PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_METHOD,
    MODEL_ROLE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON

# What the people of the department that tests the sample may do with samples.
SAMPLE_PERMISSIONS = ("sample_read_all", "sample_edit_all", "sample_handover_read_own_department")


@tagged("post_install", "-at_install")
class TestMedilabMobileCollectAgain(PhoneCalls, RequestCase):
    """A head of department scans the label of an insufficient sample on hold that their department tests and asks on
    Medilab Mobile for it to be collected again, as on the web; a tester of the department and a reader are refused."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        role = cls.env[MODEL_ROLE].create({"code": "collect_again_courier", "name": "Sample delivery staff"})
        cls.env.ref("sol_laboratory.task_type_sample_collection").write({"route": "role", "role_id": role.id})
        cls.request.action_confirm()
        staff = cls.env.ref(ADMINISTRATOR_PERSON)
        cls.sample.with_user(staff.user_id).action_receive(
            1, cls.env.ref("sol_laboratory.packaging_type_bottle"), "insufficient", "Only 50 ml"
        )
        cls.head = phone_person(cls.env, "Le Thi Hoa", "hoa.again", cls.department, SAMPLE_PERMISSIONS)
        cls.department.manager_id = cls.head.employee_id
        cls.tester = phone_person(cls.env, "Nguyen Van An", "an.again", cls.department, SAMPLE_PERMISSIONS)
        cls.reader = phone_person(
            cls.env,
            "Pham Van Doc",
            "doc.again",
            cls.department,
            ("sample_read_all", "sample_handover_read_own_department"),
        )

    def collection_tasks(self):
        return self.env[MODEL_TASK].search(
            [
                ("type_id.code", "=", SAMPLE_COLLECTION_CODE),
                ("document_model", "=", MODEL_SAMPLE),
                ("document_id", "=", self.sample.id),
            ]
        )

    def test_the_head_asks_from_the_scanned_label_for_the_sample_to_be_collected_again(self):
        scanned = self.answered(self.on_phone(self.head, "GET", f"/samples/lookup?code={self.sample.code}"))
        asked = self.answered(self.on_phone(self.head, "POST", f"/samples/{self.sample.id}/collect-again"))
        again = self.on_phone(self.head, "POST", f"/samples/{self.sample.id}/collect-again")

        self.assertTrue(scanned["can_collect_again"])
        self.assertFalse(asked["can_collect_again"])
        self.assertEqual(self.sample.status, "on_hold")
        self.assertEqual(self.sample.recollection_requested_by_id, self.head)
        self.assertEqual(len(self.collection_tasks()), 1)
        self.assertApiRefused(ACTION_REFUSED, again)

    def test_the_head_asks_from_a_portions_label_and_gets_the_sample_with_that_portion(self):
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        coliforms = self.create_parameter("Coliforms", self.group)
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": coliforms.id, "method_id": self.method.id, "department_id": microbiology.id}
        )
        self.offer(coliforms, self.sample_type, way)
        self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": coliforms.id})
        self.sample._mark_labels_printed()
        lead = self.sample.portion_ids.filtered(lambda portion: portion.department_id == self.department)
        path = f"/samples/{self.sample.id}/collect-again"

        refused = self.on_phone(self.head, "POST", f"{path}?code={self.sample.code}-9")

        self.assertApiRefused(ACTION_REFUSED, refused)
        self.assertFalse(self.sample.recollection_requested_at)

        asked = self.answered(self.on_phone(self.head, "POST", f"{path}?code={lead.code}"))

        self.assertEqual(self.sample.recollection_requested_by_id, self.head)
        self.assertEqual((asked["portion"]["code"], asked["portion"]["own"]), (lead.code, True))
        self.assertFalse(asked["can_collect_again"])

    def test_a_tester_of_the_department_and_a_reader_are_refused(self):
        seen = self.answered(self.on_phone(self.tester, "GET", f"/samples/{self.sample.id}"))
        tester = self.on_phone(self.tester, "POST", f"/samples/{self.sample.id}/collect-again")
        reader = self.on_phone(self.reader, "POST", f"/samples/{self.sample.id}/collect-again")

        self.assertFalse(seen["can_collect_again"])
        self.assertApiRefused(ACTION_REFUSED, tester)
        self.assertApiRefused(PERMISSION_DENIED, reader)
        self.assertFalse(self.sample.recollection_requested_at)
        self.assertFalse(self.collection_tasks())
