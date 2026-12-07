import base64

from odoo.tests import tagged

from .mobile_phones import PhoneCalls, phone_person
from .request_case import RequestCase
from .test_medilab_mobile_collection import AT_SITE, SIGNATURE, STAFF_PERMISSIONS
from odoo.addons.sol_laboratory.constants.laboratory_files import NOT_FOUND, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_TASK
from odoo.addons.sol_laboratory.services.record_id import persisted_id


@tagged("post_install", "-at_install")
class TestMedilabMobileHandoverCorrection(PhoneCalls, RequestCase):
    """Sample delivery staff correct on Medilab Mobile the handover record the customer signed at the site, while the
    trip's samples have not arrived, and the customer signs the correction on the phone."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.staff = phone_person(cls.env, "Le Thi Lan", "lan.fix", None, STAFF_PERMISSIONS)
        cls.colleague = phone_person(cls.env, "Tran Van Tai", "tai.fix", None, STAFF_PERMISSIONS)
        cls.reader = phone_person(cls.env, "Pham Van Doc", "doc.fix", None, ("handover_record_read_all",))
        cls.task = cls.env[MODEL_TASK].create(
            {
                "type_id": cls.env.ref("sol_laboratory.task_type_sample_collection").id,
                "name": "Collect the bottled water",
                "assignee_id": cls.staff.id,
                "document_model": cls.request._name,
                "document_id": cls.request.id,
            }
        )

    def sign(self, record_id):
        self.answered(self.confirm_signing(self.staff))
        preview = self.answered(self.on_phone(self.staff, "GET", f"/handover-records/{record_id}/preview"))
        body = {"signature": base64.b64encode(SIGNATURE).decode(), "confirmed": True, "preview_token": preview["token"]}
        return self.answered(self.on_phone(self.staff, "POST", f"/handover-records/{record_id}/sign", body))

    def at_site(self, record_id, values):
        path = f"/handover-records/{record_id}/samples/{self.sample.id}"
        bottle = self.env.ref("sol_laboratory.packaging_type_bottle")
        return self.answered(
            self.on_phone(self.staff, "PUT", path, {**AT_SITE, "packaging_type_id": bottle.id, **values})
        )

    def signed_trip(self):
        """Start the trip on the phone, record the sample as solid at the site and have the customer sign the record."""
        started = self.answered(self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/start"))
        record_id = started["handover_record_id"]
        self.at_site(record_id, {"physical_state": "solid"})
        return self.sign(record_id)

    def correct(self, record_id, person=None):
        return self.on_phone(person or self.staff, "POST", f"/handover-records/{record_id}/correct")

    def test_staff_correct_the_signed_record_and_the_arrival_receives_what_the_correction_holds(self):
        signed = self.signed_trip()

        self.assertTrue(signed["can_correct"])
        self.assertIsNone(signed["corrected_record"])
        draft = self.answered(self.correct(signed["id"]))
        again = self.answered(self.correct(signed["id"]))
        self.assertEqual(again["id"], draft["id"])
        self.assertEqual(
            (draft["status"], draft["corrected_record"], draft["can_record"], draft["can_correct"]),
            ("draft", {"id": signed["id"], "code": signed["code"]}, True, False),
        )
        [line] = draft["samples"]
        self.assertEqual(
            (line["sample_id"], line["physical_state_code"], line["actual_count"], line["packaging_type"]),
            (self.sample.id, "solid", 2, "Bottle"),
        )
        task = self.answered(self.on_phone(self.staff, "GET", f"/tasks/{self.task.id}"))
        self.assertEqual((task["handover_record_id"], task["handover_record_signed"]), (draft["id"], False))

        jar = self.env.ref("sol_laboratory.packaging_type_jar")
        self.at_site(draft["id"], {"physical_state": "liquid", "actual_count": 1, "packaging_type_id": jar.id})
        corrected = self.sign(draft["id"])
        self.answered(self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/samples-arrived", {}))

        self.assertEqual(corrected["status"], "signed")
        self.assertEqual(
            (self.sample.status, self.sample.physical_state, self.sample.received_count, self.sample.packaging_type_id),
            ("received", "liquid", 1, jar),
        )
        old = self.answered(self.on_phone(self.staff, "GET", f"/handover-records/{signed['id']}"))
        self.assertEqual((old["status"], old["samples"][0]["physical_state_code"]), ("signed", "solid"))
        self.assertFalse(old["can_correct"])

    def test_correct_is_refused_to_another_staff_member_a_reader_and_once_the_samples_arrived(self):
        signed = self.signed_trip()
        self.answered(self.on_phone(self.staff, "POST", f"/tasks/{self.task.id}/samples-arrived", {}))

        seen = self.answered(self.on_phone(self.colleague, "GET", f"/handover-records/{signed['id']}"))
        colleague = self.correct(signed["id"], self.colleague)
        reader = self.correct(signed["id"], self.reader)
        arrived = self.correct(signed["id"])
        missing = self.correct(persisted_id(self.env[MODEL_HANDOVER_RECORD].search([], order="id desc", limit=1)) + 1)

        self.assertFalse(seen["can_correct"])
        self.assertApiRefused(ACTION_REFUSED, colleague)
        self.assertApiRefused(PERMISSION_DENIED, reader)
        self.assertApiRefused(ACTION_REFUSED, arrived)
        self.assertApiRefused(NOT_FOUND, missing)
        self.assertFalse(self.env[MODEL_HANDOVER_RECORD].search([("corrected_record_id", "=", signed["id"])]))
