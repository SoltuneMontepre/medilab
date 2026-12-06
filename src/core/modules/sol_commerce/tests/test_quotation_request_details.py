from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_SEND
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestQuotationRequestDetails(OrderCase):
    """Sales checks and completes the request details on the order form; Send quotation keeps financial fields only."""

    def order_form(self, order):
        return Form(order.with_user(self.sales))

    def send_dialog(self, order):
        action = order.with_user(self.sales).with_context(medilab_quotation_dialog=True).action_send_quotation()
        return Form(self.env[MODEL_QUOTATION_SEND].with_user(self.sales).with_context(**action["context"]))

    def test_send_quotation_dialog_keeps_financial_fields_only(self):
        order = self.make_quotable_order()

        self.send_dialog(order)
        wizard_fields = self.env[MODEL_QUOTATION_SEND]._fields

        for removed in (
            "report_party_name",
            "invoice_party_name",
            "purpose",
            "customer_note",
            "report_language",
            "sample_ids",
        ):
            self.assertNotIn(removed, wizard_fields)

    def test_both_parties_start_from_the_customer(self):
        order = self.make_quotable_order()

        form = self.order_form(order)

        for prefix in ("report", "invoice"):
            self.assertEqual(form[f"{prefix}_party_name"], self.customer.name)
            self.assertIn(self.customer.street, assert_instance(form[f"{prefix}_party_address"], str))
            self.assertEqual(form[f"{prefix}_party_contact"], self.contact.name)
            self.assertEqual(form[f"{prefix}_party_email"], self.contact.email)
        self.assertNotEqual(order.report_party_id, order.invoice_party_id)

    def test_changing_one_party_leaves_the_other(self):
        order = self.make_quotable_order()

        form = self.order_form(order)
        form.report_party_name = "Cong ty Thuc pham Sao Mai"
        form.save()

        self.assertEqual(order.report_party_id.name, "Cong ty Thuc pham Sao Mai")
        self.assertEqual(order.invoice_party_id.name, self.customer.name)

        form = self.order_form(order)
        form.invoice_party_vat = "0312345678"
        form.save()

        self.assertEqual(order.invoice_party_id.vat, "0312345678")
        self.assertFalse(order.report_party_id.vat)

    def test_sending_without_the_report_party_address_is_refused(self):
        order = self.make_quotable_order()
        form = self.order_form(order)
        form.report_party_address = False
        form.report_party_name = False
        form.save()

        wizard = self.send_dialog(order).save()
        with self.assertRaisesRegex(UserError, "party on the report.*Name.*Address"):
            wizard.action_send()
        self.assertFalse(order.quotation_ids)

    def test_the_customer_request_and_samples_are_kept_in_both_languages(self):
        order = self.make_quotable_order()
        order._assign_samples()
        sample = order.sample_ids
        sample.write(
            {
                "name_vi": "Nuoc khoang La Vie 500 mL, lo 2411",
                "name_en": "La Vie mineral water 500 mL, lot 2411",
                "amount_vi": "2 chai",
                "amount_en": "2 bottles",
            }
        )
        form = self.order_form(order)
        form.purpose = "Product declaration"
        form.printed_copies = 2
        form.save()

        self.send_dialog(order).save().action_send()

        sample.invalidate_recordset()
        self.assertEqual(sample.with_context(lang="vi_VN").customer_sample_name, "Nuoc khoang La Vie 500 mL, lo 2411")
        self.assertEqual(sample.with_context(lang="en_US").customer_sample_name, "La Vie mineral water 500 mL, lot 2411")
        self.assertEqual(sample.with_context(lang="vi_VN").customer_amount, "2 chai")
        self.assertEqual(sample.with_context(lang="en_US").customer_amount, "2 bottles")
        self.assertEqual(order.purpose, "Product declaration")
        self.assertEqual(order.printed_copies, 2)
        self.assertEqual(order._latest_quotation().status, "sent")

    def test_the_testing_fields_regulation_and_retention_are_shown(self):
        order = self.make_quotable_order()
        order._assign_samples()

        form = self.order_form(order)

        self.assertEqual(form.testing_fields, self.method.field_id.name)
        self.assertEqual(order.sample_ids.retention, "Not retained")

    def test_confirming_copies_the_details_onto_the_test_request_and_invoices(self):
        order = self.make_quotable_order()
        form = self.order_form(order)
        form.report_party_name = "Cong ty Thuc pham Sao Mai"
        form.report_party_address = "45 Le Loi, Quan 1"
        form.purpose = "Product declaration"
        form.return_untested = True
        form.return_note = "Return the rest of the sample at report pickup"
        form.delivery_method = "post"
        form.delivery_address = "45 Le Loi, Quan 1"
        form.printed_copies = 2
        form.customer_note = "Keep the bottles upright"
        form.report_language = "en"
        form.save()

        self.send_dialog(order).save().action_send()
        self.pay_advance(order)

        order.with_user(self.sales).action_confirm_order()

        request = order.test_request_id
        self.assertEqual(request.purpose, "Product declaration")
        self.assertTrue(request.return_untested)
        self.assertEqual(request.return_note, "Return the rest of the sample at report pickup")
        self.assertEqual(request.delivery_method, "post")
        self.assertEqual(request.delivery_address, "45 Le Loi, Quan 1")
        self.assertEqual(request.printed_copies, 2)
        self.assertEqual(request.customer_note, "Keep the bottles upright")
        self.assertEqual(request.report_language, "en")
        self.assertEqual(request.report_party_id.name, "Cong ty Thuc pham Sao Mai")
        self.assertNotEqual(request.report_party_id, order.report_party_id)
        self.assertEqual(request._report_party_lines(), ("Cong ty Thuc pham Sao Mai", "45 Le Loi, Quan 1"))
        invoices = order.invoice_ids.filtered(lambda move: move.move_type == "out_invoice")
        self.assertTrue(invoices)
        self.assertEqual(invoices.invoice_party_id, order.invoice_party_id)
