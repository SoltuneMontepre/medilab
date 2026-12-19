from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER, MODEL_SUPPORT_REQUEST
from odoo.addons.sol_commerce.constants.support import SUPPORT_CLOSED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST_RAISE,
    MODEL_PERMISSION,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.change_request_case import ChangeRequestCase

SUPPORT_PERMISSIONS = ("support.request.read.all", "support.request.create.all", "support.request.edit.all")


@tagged("post_install", "-at_install")
class TestSupportRequestCorrection(ChangeRequestCase):
    """The salesperson handling a support request asks the laboratory to correct the issued report of its order, which
    the report's change-request chain then approves; the request shows each correction raised from it and its status."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.salesperson = cls.create_person("Nguyen Thi Thu", login="thu.correction")
        cls.salesperson.permission_ids |= cls.env[MODEL_PERMISSION].search([("code", "in", SUPPORT_PERMISSIONS)])
        contact = cls.env["res.partner"].create({"name": "Bui Thi Mai", "parent_id": cls.customer.partner_id.id})
        cls.order = cls.env[MODEL_SALE_ORDER].create(
            {
                "partner_id": contact.id,
                "customer_id": cls.customer.partner_id.id,
                "source": "portal",
                "order_status": "confirmed",
                "user_id": cls.salesperson.user_id.id,
                "test_request_id": cls.request.id,
            }
        )
        cls.support = cls.env[MODEL_SUPPORT_REQUEST].create(
            {
                "customer_id": cls.customer.id,
                "order_id": cls.order.id,
                "subject": "The report shows our old company name",
            }
        )

    def request_correction(self, change="Reissue the report with the customer's new registered name."):
        """The salesperson's Request Correction on the support request, confirmed with the change."""
        action = self.as_person(self.support, self.salesperson).action_request_correction()
        dialog = (
            self.env[MODEL_CHANGE_REQUEST_RAISE]
            .with_user(self.salesperson.user_id)
            .with_context(action["context"])
            .create({"requested_change": change})
        )
        return dialog, dialog.action_raise()

    def test_the_salesperson_asks_for_a_correction_of_the_orders_issued_report(self):
        self.complete()
        self.sign()
        report = self.report()
        self.assertEqual(self.support.report_code, report.code)
        self.assertFalse(self.support.correction_summary)

        dialog, closed = self.request_correction()

        self.assertEqual(closed, {"type": "ir.actions.act_window_close"})
        self.assertEqual((dialog.document_model, dialog.document_id), (MODEL_TEST_REPORT, report.id))
        request = self.support.change_request_ids
        self.assertEqual((request.document_model, request.document_id), (MODEL_TEST_REPORT, report.id))
        self.assertEqual(request.requested_by_id, self.salesperson)
        self.assertEqual(request.reason, f"Support request {self.support.code}: {self.support.subject}")
        labels = dict(request._fields["status"]._description_selection(self.env))
        self.assertEqual(self.support.correction_summary, f"{request.code} {labels[request.status or '']}")
        note = self.support.message_ids[:1]
        self.assertIn(f"Change request {request.code} asks the laboratory to correct report", note.body or "")

        self.sign(request)
        self.support.invalidate_recordset(["correction_summary"])
        self.assertEqual(self.support.correction_summary, f"{request.code} {labels[request.status or '']}")
        self.assertEqual(request.status, "applied")

    def test_an_order_without_an_issued_report_has_nothing_to_correct(self):
        with self.assertRaisesRegex(UserError, "no issued report to correct"):
            self.as_person(self.support, self.salesperson).action_request_correction()

    def test_a_closed_support_request_asks_for_no_correction(self):
        self.complete()
        self.sign()
        self.support.status = SUPPORT_CLOSED

        with self.assertRaisesRegex(UserError, "is closed"):
            self.as_person(self.support, self.salesperson).action_request_correction()

    def test_a_support_request_asks_to_correct_only_its_orders_report(self):
        self.complete()
        self.sign()
        dialog = (
            self.env[MODEL_CHANGE_REQUEST_RAISE]
            .with_user(self.salesperson.user_id)
            .create(
                {
                    "document_model": MODEL_TEST_REPORT,
                    "document_id": persisted_id(self.report()) + 1,
                    "support_request_id": self.support.id,
                    "requested_change": "Reissue the report.",
                    "reason": "Wrong name.",
                }
            )
        )

        with self.assertRaisesRegex(UserError, "its order's report only"):
            dialog.action_raise()
        self.assertFalse(self.support.change_request_ids)
