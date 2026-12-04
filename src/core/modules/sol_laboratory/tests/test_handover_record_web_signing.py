import base64

from odoo import fields
from odoo.fields import Command
from odoo.tests import HttpCase, tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import phone_person
from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, signing_code
from .test_signing_browser import CHROME_ON_WINDOWS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SIGNING,
    MODEL_SIGNING_CONFIRMATION,
)

# What sample delivery staff may do with handover records, as the demo staff may.
STAFF_PERMISSIONS = (
    "handover_record_read_all",
    "handover_record_edit_all",
    "handover_record_sample_read_all",
    "test_request_read_all",
    "sample_read_all",
    "customer_read_all",
)


@tagged("post_install", "-at_install")
class TestHandoverRecordWebSigning(HttpCase, RequestCase):
    """The customer's signature on a handover record on the web: the browser it was signed in is recorded with its
    platform, as the phone is when the customer signs on Medilab Mobile."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = phone_person(cls.env, "Le Thi Lan", "lan.web.signing", None, STAFF_PERMISSIONS)
        cls.request.action_confirm()
        cls.record = cls.env[MODEL_HANDOVER_RECORD].create(
            {
                "request_id": cls.request.id,
                "handed_over_at": fields.Datetime.now(),
                "handed_over_by_name": "Tran Van Khach",
                "received_by_id": cls.staff.id,
                "sample_ids": [
                    Command.create({"sample_id": cls.sample.id, "quantity": "1 bottle", "condition": "good"})
                ],
            }
        )

    def call(self, model, method, args):
        return self.make_jsonrpc_request(
            f"/web/dataset/call_kw/{model}/{method}",
            {"model": model, "method": method, "args": args, "kwargs": {}},
            headers={"User-Agent": CHROME_ON_WINDOWS},
        )

    def test_signing_in_a_browser_records_the_browser_and_its_platform(self):
        self.authenticate(self.staff.user_id.login, PASSWORD)
        step = self.call(MODEL_SIGNING_CONFIRMATION, "create", [{"code": signing_code()}])
        self.call(MODEL_SIGNING_CONFIRMATION, "action_confirm", [[step]])
        signing = self.call(MODEL_HANDOVER_RECORD, "action_open_customer_signing", [[self.record.id]])
        self.assertEqual(signing["res_model"], MODEL_HANDOVER_RECORD_SIGNING)
        self.call(
            MODEL_HANDOVER_RECORD_SIGNING,
            "write",
            [[signing["res_id"]], {"read_to_end": True, "signature": base64.b64encode(SIGNATURE_PNG).decode()}],
        )

        self.call(MODEL_HANDOVER_RECORD_SIGNING, "action_confirm", [[signing["res_id"]]])

        self.record.invalidate_recordset()
        self.assertEqual(self.record.status, "signed")
        self.assertEqual(self.record.signed_browser, "Chrome 131.0.0.0 (Windows)")
        self.assertFalse(self.record.signed_device_id)
        # Medilab Mobile shows the browser where it shows the phone a record was signed on.
        detail = self.record.with_user(self.staff.user_id)._mobile_detail()
        self.assertEqual(detail["signed_device"], "Chrome 131.0.0.0 (Windows)")
