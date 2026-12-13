from datetime import date, datetime, timedelta

from lxml import etree

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_SEND, MODEL_SAMPLE_COLLECTION_START
from odoo.addons.sol_commerce.constants.xml_ids import QUOTATION_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TEST_REQUEST

SATURDAY = 5


@tagged("post_install", "-at_install")
class TestQuotationSendDialog(OrderCase):
    """Sales sets the quotation's prices, discounts, payment and recipient when sending the quotation; Lead is tested
    in 5 working days."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parameter.method_ids.turnaround_days = 5

    def dialog(self, order):
        action = order.with_user(self.sales).with_context(medilab_quotation_dialog=True).action_send_quotation()
        self.assertEqual(action["res_model"], MODEL_QUOTATION_SEND)
        return Form(self.env[MODEL_QUOTATION_SEND].with_user(self.sales).with_context(**action["context"]))

    def test_the_button_asks_for_the_deadline_before_sending(self):
        order = self.make_quotable_order()

        form = self.dialog(order)
        deadline = form.payment_deadline
        assert isinstance(deadline, datetime)
        self.assertGreater(deadline, fields.Datetime.now())
        self.assertFalse(order.quotation_ids)
        form.save().action_send()

        self.assertEqual(order._latest_quotation().status, "sent")

    def test_the_dialog_does_not_open_before_the_order_has_its_pickup_day(self):
        order = self.make_quotable_order()
        order.expected_collection_date = False

        with self.assertRaisesRegex(UserError, "Give the expected pickup day before sending the quotation."):
            order.with_user(self.sales).with_context(medilab_quotation_dialog=True).action_send_quotation()

    def test_a_revision_is_due_the_configured_days_after_it_is_sent(self):
        order = self.make_quotable_order()
        self.dialog(order).save().action_send()
        first_deadline = order.payment_deadline
        order.with_user(self.sales).action_revise_quotation()

        with self.mock_datetime_and_now(fields.Datetime.now() + timedelta(hours=1)):
            deadline = self.dialog(order).payment_deadline

        assert isinstance(deadline, datetime)
        assert isinstance(first_deadline, datetime)
        self.assertGreater(deadline, first_deadline)

    def test_the_expected_return_date_counts_from_the_pickup_day(self):
        order = self.make_quotable_order()
        pickup = date.today() + timedelta(days=21)
        requests = self.env[MODEL_TEST_REQUEST]
        before = order.committed_date

        order.expected_collection_date = pickup

        committed, turnaround = order.committed_date, requests._date_after_working_days(pickup, 5)
        assert isinstance(committed, date)
        assert isinstance(before, date)
        assert isinstance(turnaround, date)
        self.assertGreaterEqual(committed, turnaround)
        self.assertLess(before, committed)

    def test_a_requested_date_before_the_pickup_estimate_is_not_copied(self):
        # Picked up today the samples would meet the requested date; picked up in three weeks they would not.
        order = self.make_quotable_order()
        requests = self.env[MODEL_TEST_REQUEST]
        order.requested_date = requests._date_after_working_days(date.today() + timedelta(days=1), 5)
        order.expected_collection_date = date.today() + timedelta(days=21)
        # The requested date is then earlier than the standard return date: Sales declines priority.
        order.with_user(self.sales).action_decline_priority()

        self.dialog(order).save().action_send()

        committed, requested = order.committed_date, order.requested_date
        assert isinstance(committed, date)
        assert isinstance(requested, date)
        self.assertGreater(committed, requested)

    def test_a_past_pickup_day_is_refused(self):
        order = self.make_quotable_order()
        order.expected_collection_date = date.today() - timedelta(days=1)

        with self.assertRaisesRegex(UserError, "pickup day"):
            self.dialog(order).save().action_send()
        self.assertFalse(order.quotation_ids)

    def test_the_collection_appointment_starts_on_the_pickup_day(self):
        order = self.make_quotable_order()
        pickup = date.today() + timedelta(days=3)
        # A pickup at the weekend moves to the next working day.
        while pickup.weekday() >= SATURDAY:
            pickup += timedelta(days=1)
        order.expected_collection_date = pickup
        self.dialog(order).save().action_send()

        start = (
            self.env[MODEL_SAMPLE_COLLECTION_START]
            .with_user(self.sales)
            .with_context(default_order_id=order.id)
            .default_get(["appointment"])
        )

        self.assertEqual(self.env[MODEL_SAMPLE_TEST]._local_day(start["appointment"]), pickup)

    def test_sales_can_update_the_recipient_contact_and_send(self):
        order = self.make_quotable_order()

        form = self.dialog(order)
        form.partner_email = "updated@example.com"
        form.partner_phone = "0909123456"
        form.save().action_send()

        self.assertEqual(order.partner_id.email, "updated@example.com")
        self.assertEqual(order.partner_id.phone, "0909123456")
        self.assertEqual(order._latest_quotation().status, "sent")

    def test_the_dialog_changes_the_order_only_when_sending(self):
        # The quotation discount is given on the order form, so no button of the dialog but Send writes a discount.
        buttons = etree.fromstring(self.env[MODEL_QUOTATION_SEND].get_view(view_type="form")["arch"]).xpath("//button")
        assert isinstance(buttons, list)
        names = {
            button.get("name") or button.get("special") or ""
            for button in buttons
            if isinstance(button, etree._Element)
        }

        self.assertEqual(sorted(names), ["action_preview", "action_send", "cancel"])
        self.assertNotIn("discount_percentage", self.env[MODEL_QUOTATION_SEND]._fields)

    def test_changing_the_advance_clears_its_value(self):
        form = self.dialog(self.make_quotable_order())
        form.advance_mode = "percentage"
        form.advance_value = 30

        form.advance_mode = "fixed"

        self.assertEqual(form.advance_value, 0)

    def test_the_preview_opens_the_quotation_in_the_viewer(self):
        order = self.make_quotable_order()

        action = self.dialog(order).save().action_preview()

        report = self.env.ref(QUOTATION_REPORT)
        self.assertEqual(
            action,
            {
                "type": "ir.actions.act_url",
                "url": f"/medilab/pdf-viewer/reports/{report.id}/{order.id}",
                "target": "new",
            },
        )

    def test_a_past_payment_deadline_is_refused(self):
        order = self.make_quotable_order()
        form = self.dialog(order)
        form.payment_deadline = fields.Datetime.now() - timedelta(hours=1)

        with self.assertRaisesRegex(UserError, "payment deadline"):
            form.save().action_send()
        self.assertFalse(order.quotation_ids)
