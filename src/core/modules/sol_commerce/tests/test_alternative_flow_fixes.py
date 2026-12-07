from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import (
    MODEL_CUSTOMER_SALES_TERMS,
    MODEL_QUOTATION_DECLINE,
    MODEL_QUOTATION_SEND,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_commerce.constants.notifications import EVENT_QUOTATION_APPROVAL_REQUESTED
from odoo.addons.sol_commerce.constants.orders import ADVANCE_NONE, COLLECTION_DROP_OFF, COLLECTION_PICKUP
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER
from odoo.addons.sol_commerce.constants.tasks import QUOTATION_APPROVAL_ACTION
from odoo.addons.sol_laboratory.constants.approvals import PURPOSE_SIGNING
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_CHAIN,
    MODEL_APPROVAL_LEVEL,
    MODEL_CUSTOMER,
    MODEL_MAIL_MESSAGE,
    MODEL_PERMISSION,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_RECEPTION_ACTION, SAMPLE_RECEPTION_CODE
from odoo.addons.sol_laboratory.tests.signing_ready import make_ready


@tagged("post_install", "-at_install")
class TestAlternativeFlowFixes(OrderCase):
    """Covers the e-commerce fixes from issue #989."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chains = cls.env[MODEL_APPROVAL_CHAIN].with_context(active_test=False)
        chain = chains.search([("document_model", "=", MODEL_SALE_ORDER), ("purpose", "=", PURPOSE_SIGNING)])
        chain = chain or chains.create(
            {"document_model": MODEL_SALE_ORDER, "purpose": PURPOSE_SIGNING, "name": "Quotation approval"}
        )
        chain.active = True
        chain.level_ids.unlink()
        cls.env[MODEL_APPROVAL_LEVEL].create(
            {
                "chain_id": chain.id,
                "sequence": 10,
                "name": "Head of Sales",
                "role_id": cls.head_person.role_ids.id,
                "can_reject": True,
            }
        )
        cls.head_person.permission_ids |= cls.env[MODEL_PERMISSION].search(
            [("code", "in", ("order.sign.all", "customer.sales_terms.read.all", "customer.sales_terms.edit.all"))]
        )
        make_ready(cls.head_person)
        cls.env["ir.config_parameter"].set_float(APPROVAL_DISCOUNT_PARAMETER, 20)
        approval_type = cls.env[MODEL_TASK_TYPE].search([("code", "=", "quotation_approval")], limit=1)
        approval_type.role_id = cls.head_person.role_ids[:1]

    def test_quotation_approval_request_creates_task_and_notifies_head_of_sales(self):
        order = self.make_quotable_order()
        order._catalog_lines().discount = 30

        messages = self.env[MODEL_MAIL_MESSAGE]
        with patch.object(type(messages), "raise_event", autospec=True) as raised:
            order.with_user(self.sales).action_request_approval()

        tasks = self.env[MODEL_TASK].search(
            [
                ("document_model", "=", MODEL_SALE_ORDER),
                ("document_id", "=", order.id),
                ("action", "=", QUOTATION_APPROVAL_ACTION),
            ]
        )
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks.status, "open")
        notices = [call for call in raised.call_args_list if call.args[1] == EVENT_QUOTATION_APPROVAL_REQUESTED]
        self.assertEqual(len(notices), 1)
        self.assertIn(self.head.partner_id, notices[0].kwargs["partners"])

        # Declining closes the task; re-requesting creates a new task and notifies again.
        self.env[MODEL_QUOTATION_DECLINE].with_user(self.head).create(
            {"order_id": order.id, "reason": "Discount too high"}
        ).action_decline()
        self.assertEqual(tasks.status, "done")
        self.assertEqual(tasks.assignee_id, self.head_person)

        with patch.object(type(messages), "raise_event", autospec=True) as raised_again:
            order.with_user(self.sales).action_request_approval()

        open_tasks = self.env[MODEL_TASK].search(
            [
                ("document_model", "=", MODEL_SALE_ORDER),
                ("document_id", "=", order.id),
                ("action", "=", QUOTATION_APPROVAL_ACTION),
                ("status", "=", "open"),
            ]
        )
        self.assertEqual(len(open_tasks), 1)
        notices_again = [
            call for call in raised_again.call_args_list if call.args[1] == EVENT_QUOTATION_APPROVAL_REQUESTED
        ]
        self.assertEqual(len(notices_again), 1)

    def test_confirming_drop_off_order_creates_counter_reception_task_only_for_drop_off(self):
        reception_type = self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_RECEPTION_CODE)], limit=1)
        reception_type.role_id = self.head_person.role_ids[:1]

        drop_off = self.make_quotable_order()
        drop_off.collection_method = COLLECTION_DROP_OFF
        drop_off.with_user(self.sales).action_send_quotation()
        self.pay_advance(drop_off)
        drop_off.with_user(self.sales).action_confirm_order()

        drop_off_tasks = self.env[MODEL_TASK].search(
            [
                ("document_model", "=", MODEL_TEST_REQUEST),
                ("document_id", "=", drop_off.test_request_id.id),
                ("action", "=", SAMPLE_RECEPTION_ACTION),
            ]
        )
        self.assertEqual(len(drop_off_tasks), 1)
        self.assertEqual(drop_off_tasks.status, "open")

        pickup = self.make_quotable_order()
        pickup.collection_method = COLLECTION_PICKUP
        pickup.collection_address = "456 Le Loi, HCMC"
        pickup.with_user(self.sales).action_send_quotation()
        self.pay_advance(pickup)
        pickup.with_user(self.sales).action_confirm_order()

        pickup_tasks = self.env[MODEL_TASK].search(
            [
                ("document_model", "=", MODEL_TEST_REQUEST),
                ("document_id", "=", pickup.test_request_id.id),
                ("action", "=", SAMPLE_RECEPTION_ACTION),
            ]
        )
        self.assertFalse(pickup_tasks)

    def test_changing_the_collection_method_after_confirmation_follows_with_the_reception_task(self):
        reception_type = self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_RECEPTION_CODE)], limit=1)
        reception_type.role_id = self.head_person.role_ids[:1]
        order = self.make_quotable_order()
        order.collection_method = COLLECTION_DROP_OFF
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        order.with_user(self.sales).action_confirm_order()

        def reception_tasks():
            return self.env[MODEL_TASK].search(
                [
                    ("document_model", "=", MODEL_TEST_REQUEST),
                    ("document_id", "=", order.test_request_id.id),
                    ("action", "=", SAMPLE_RECEPTION_ACTION),
                ]
            )

        order.with_user(self.sales).write({"collection_method": COLLECTION_PICKUP, "collection_address": "456 Le Loi"})
        self.assertEqual(reception_tasks().mapped("status"), ["cancelled"])

        order.with_user(self.sales).write({"collection_method": COLLECTION_DROP_OFF})
        self.assertEqual(sorted(reception_tasks().mapped("status")), ["cancelled", "open"])

    def test_the_sales_terms_of_a_partner_the_caller_cannot_read_are_refused(self):
        partner = self.env["res.partner"].create({"name": "Other Lab Customer"})
        self.env[MODEL_CUSTOMER].create({"partner_id": partner.id})

        with self.assertRaises(AccessError):
            partner.with_user(self.portal).action_open_sales_terms()

    def test_sales_reads_no_advance_label_in_vietnamese_and_head_toggles_credit_on_partner(self):
        order_meta = (
            self.env[MODEL_SALE_ORDER]
            .with_user(self.sales)
            .with_context(lang="vi_VN")
            .fields_get(["advance_mode"], ["selection"])["advance_mode"]
        )
        order_choices = dict(order_meta["selection"])
        self.assertIn(ADVANCE_NONE, order_choices)
        self.assertEqual(order_choices[ADVANCE_NONE], "Không tạm ứng")

        # Send quotation wizard still restricts No advance to Head of Sales.
        wizard_meta = (
            self.env[MODEL_QUOTATION_SEND]
            .with_user(self.sales)
            .fields_get(["advance_mode"], ["selection"])["advance_mode"]
        )
        self.assertNotIn(ADVANCE_NONE, dict(wizard_meta["selection"]))

        # Head of Sales can open Sales Terms directly from res.partner and toggle allow_credit; Sales cannot.
        partner = self.customer
        customer = self.env[MODEL_CUSTOMER].sudo().search([("partner_id", "=", partner.id)], limit=1)
        action = partner.with_user(self.head).action_open_sales_terms()
        self.assertEqual(action["res_model"], MODEL_CUSTOMER_SALES_TERMS)
        self.assertEqual(action["context"]["default_customer_id"], customer.id)

        terms = (
            self.env[MODEL_CUSTOMER_SALES_TERMS]
            .with_user(self.head)
            .create({"customer_id": customer.id, "allow_credit": True})
        )
        self.assertTrue(terms.allow_credit)

        with self.assertRaises(AccessError):
            terms.with_user(self.sales).write({"allow_credit": False})
