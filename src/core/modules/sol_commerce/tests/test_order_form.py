from ast import literal_eval

from lxml import etree

from odoo import fields
from odoo.tests import Form, new_test_user, tagged
from odoo.tests.form import O2MProxy
from odoo.tools.safe_eval import safe_eval

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import (
    MODEL_PRODUCT_PRODUCT,
    MODEL_PRODUCT_TEMPLATE,
    MODEL_SALE_ORDER,
    MODEL_SALE_ORDER_LINE,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TYPE
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

# Odoo's own order actions that go around MediLab's quotation, confirmation and cancellation.
ODOO_HEADER_ACTIONS = (
    "action_quotation_send",
    "action_confirm",
    "sale.action_report_saleorder",
    "action_preview_sale_order",
    "action_cancel",
    "action_draft",
)
HIDDEN = ("1", "True")
LINES = "//page[@name='order_lines']/field[@name='product_line_ids']"
LINE_FORM = f"{LINES}/form"


@tagged("post_install", "-at_install")
class TestOrderForm(OrderCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.arch = etree.fromstring(cls.env[MODEL_SALE_ORDER].get_view(view_type="form")["arch"])

    def _nodes(self, path, **variables):
        found = self.arch.xpath(path, **variables)
        assert isinstance(found, list)
        return [node for node in found if isinstance(node, etree._Element)]

    def test_header_shows_no_odoo_order_action(self):
        for name in ODOO_HEADER_ACTIONS:
            for button in self._nodes("//header/button[@name=$name]", name=name):
                with self.subTest(name=name, string=button.get("string")):
                    self.assertIn(button.get("invisible"), HIDDEN)

    def test_create_invoice_follows_the_invoice_permission(self):
        accountant = new_test_user(
            self.env, login="form_accountant", groups="base.group_user,account.group_account_invoice"
        )
        self.other_person.permission_ids |= self.env.ref("sol_commerce.permission_order_invoice_all")
        for user, expected in ((self.sales, 0), (self.other_sales, 2), (accountant, 2)):
            with self.subTest(user=user.login):
                arch = etree.fromstring(self.env[MODEL_SALE_ORDER].with_user(user).get_view(view_type="form")["arch"])
                buttons = arch.xpath("//header/button[@id='create_invoice' or @id='create_invoice_percentage']")
                assert isinstance(buttons, list)
                self.assertEqual(len(buttons), expected)

    def test_header_shows_one_status_bar(self):
        bars = self._nodes("//header/field[@widget='statusbar']")
        visible = [bar.get("name") for bar in bars if bar.get("invisible") not in HIDDEN]
        self.assertEqual(visible, ["order_status"])

    def test_payment_badge_is_labelled_in_the_user_language(self):
        for lang, not_paid, partial in (
            ("vi_VN", "Chưa thanh toán", "Thanh toán một phần"),
            ("en_US", "Not paid", "Partially paid"),
        ):
            with self.subTest(lang=lang):
                badge = self.env[MODEL_SALE_ORDER].with_context(lang=lang).fields_get(["payment_badge_status"])
                labels = dict(badge["payment_badge_status"]["selection"])
                self.assertEqual((labels["not_paid"], labels["partial"]), (not_paid, partial))

    def test_customer_comes_before_its_contact(self):
        names = [
            field.get("name") for field in self._nodes("//sheet//field[@name='customer_id' or @name='partner_id']")
        ]
        self.assertEqual(names[:2], ["customer_id", "partner_id"])

    def test_saving_reads_the_contact_back_without_its_company(self):
        order = self.make_quotable_order()
        specification = {"partner_id": {"fields": {"display_name": {}}}}

        [saved] = order.web_save({"expected_collection_date": order._collection_days()[1]}, specification)

        self.assertEqual(saved["partner_id"]["display_name"], self.contact.name)

    def test_contact_is_hidden_for_an_individual(self):
        contact = self._nodes("//sheet//field[@name='partner_id']")[0]
        self.assertIn("customer_id and not customer_is_company", contact.get("invisible") or "")
        self.assertIn("not customer_id", contact.get("readonly") or "")

    def test_only_customers_can_be_chosen(self):
        customer = self._nodes("//sheet//field[@name='customer_id']")[0]
        self.assertEqual(customer.get("domain"), "[('customer_ids', '!=', False)]")

    def test_form_shows_no_price_list(self):
        for node in self._nodes("//sheet//*[@name='pricelist_id' or @for='pricelist_id']"):
            with self.subTest(tag=node.tag):
                parent = node.getparent()
                hidden = node.get("invisible") in HIDDEN or (parent is not None and parent.get("invisible") in HIDDEN)
                self.assertTrue(hidden)

    def test_form_shows_no_delivery_date(self):
        nodes = self._nodes("//sheet//*[@for='commitment_date' or @name='commitment_date_div']")
        self.assertTrue(nodes)
        for node in nodes:
            with self.subTest(tag=node.tag, string=node.get("string")):
                self.assertIn(node.get("invisible"), HIDDEN)

    def test_customer_and_contact_cannot_be_created_from_the_order(self):
        customer = self._nodes("//sheet//field[@name='customer_id']")[0]
        customer_options = literal_eval(assert_instance(customer.get("options"), str))
        self.assertTrue(customer_options.get("no_quick_create"))
        self.assertFalse(customer_options.get("no_create"))
        contact = self._nodes("//sheet//field[@name='partner_id']")[0]
        self.assertTrue(literal_eval(assert_instance(contact.get("options"), str)).get("no_create"))

    def test_sample_master_data_cannot_be_created_from_the_order(self):
        fields_meta = self.env[MODEL_SALE_ORDER_LINE].fields_get(["sample_type_id"])
        self.assertEqual(fields_meta["sample_type_id"]["domain"], "[('id', 'in', offered_sample_type_ids)]")
        for path in (
            "//list[@name='sol_list']//field[@name='sample_type_id']",
            f"{LINE_FORM}//field[@name='sample_type_id']",
        ):
            with self.subTest(path=path):
                field = self._nodes(path)[0]
                self.assertTrue(literal_eval(assert_instance(field.get("options"), str)).get("no_create"))
        for name in ("sample_id", "expected_sample_count", "expected_sample_summary"):
            with self.subTest(readonly=name):
                self.assertEqual(
                    self._nodes(f"//list[@name='sol_list']//field[@name='{name}']")[0].get("readonly"), "1"
                )

    def test_package_parameter_rows_save_their_read_only_sample_type(self):
        for path in (
            "//list[@name='sol_list']//field[@name='sample_type_id']",
            f"{LINE_FORM}//field[@name='sample_type_id']",
        ):
            with self.subTest(path=path):
                self.assertEqual(self._nodes(path)[0].get("force_save"), "1")

    def test_package_parameter_rows_expose_only_way_of_testing_in_the_list(self):
        product = self._nodes("//list[@name='sol_list']//field[@name='product_template_id']")[0]
        self.assertIn("linked_line_id", product.get("readonly") or "")
        self.assertIn("linked_virtual_id", product.get("readonly") or "")
        for name in (
            "sequence",
            "sample_type_id",
            "expected_sample_count",
            "expected_sample_summary",
            "product_uom_qty",
            "price_unit",
            "price_subtotal",
        ):
            with self.subTest(field=name):
                node = self._nodes(f"//list[@name='sol_list']//field[@name='{name}']")[0]
                self.assertIn("linked_line_id", node.get("invisible") or "")
                self.assertIn("linked_virtual_id", node.get("invisible") or "")

    def test_the_tax_is_set_on_the_order_not_on_its_lines(self):
        tax = self._nodes("//list[@name='sol_list']//field[@name='tax_ids']")[0]
        self.assertTrue(tax.get("column_invisible"))
        self.assertTrue(self._nodes("//field[@name='order_tax_id']"))

    def test_vietnamese_tells_customer_and_contact_apart(self):
        fields = self.env[MODEL_SALE_ORDER].with_context(lang="vi_VN").fields_get(["customer_id", "partner_id"])
        self.assertEqual(fields["customer_id"]["string"], "Khách Hàng")
        self.assertEqual(fields["partner_id"]["string"], "Liên Hệ")

    def test_lines_offer_no_section_note_or_odoo_catalog(self):
        for view in ("list", "kanban"):
            with self.subTest(view=view):
                controls = self._nodes(f"{LINES}/{view}/control/*")
                self.assertEqual({control.get("name") for control in controls}, {"add_product_control"})
        self.assertFalse(self._nodes("//widget[@name='combo_menu']"))

    def test_line_is_a_parameter_or_package_on_a_sample(self):
        shown = self._nodes("//list[@name='sol_list']/column[@name='product_and_description']/field")
        names = [field.get("name") for field in shown if field.get("invisible") not in HIDDEN]
        self.assertEqual(names, ["product_template_id"])
        product = shown[0]
        self.assertNotIn("optional", product.attrib)
        self.assertIn("('parameter_id', '!=', False)", (product.get("domain") or ""))
        self.assertIn("('service_package_id', '!=', False)", (product.get("domain") or ""))
        columns = [child.get("name") for child in self._nodes("//list[@name='sol_list']/*")]
        self.assertEqual(columns[columns.index("product_and_description") + 1], "sample_id")
        delivered = self._nodes("//list[@name='sol_list']/column[field[@name='qty_delivered']]")
        self.assertEqual(delivered[0].get("column_invisible"), "1")

    def test_line_domain_offers_only_parameters_and_packages(self):
        plain = self.env[MODEL_PRODUCT_TEMPLATE].create({"name": "Courier fee"})
        cases = (
            (MODEL_PRODUCT_TEMPLATE, "//list[@name='sol_list']//field[@name='product_template_id']", lambda p: p),
            (MODEL_PRODUCT_PRODUCT, f"{LINE_FORM}//field[@name='product_id']", lambda p: p.product_variant_id),
        )
        for model, path, variant in cases:
            with self.subTest(model=model):
                domain = assert_instance(self._nodes(path)[0].get("domain"), str)
                offered = dynamic_model(self.env, model).search(safe_eval(domain, {"sample_type_id": False}))
                self.assertIn(variant(self.lead_product), offered)
                self.assertIn(variant(self.package_product), offered)
                self.assertNotIn(variant(plain), offered)
                self.assertFalse(offered.filtered(lambda p: not (p["parameter_id"] or p["service_package_id"])))

    def test_line_domain_offers_only_what_the_chosen_sample_type_can_be_ordered_on(self):
        surface_water = self.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water", "code": "LM-DOMAIN-SURF"})
        self.offer(self.parameter, surface_water)
        cases = (
            (MODEL_PRODUCT_TEMPLATE, "//list[@name='sol_list']//field[@name='product_template_id']", lambda p: p),
            (MODEL_PRODUCT_PRODUCT, f"{LINE_FORM}//field[@name='product_id']", lambda p: p.product_variant_id),
        )
        for model, path, variant in cases:
            with self.subTest(model=model):
                domain = assert_instance(self._nodes(path)[0].get("domain"), str)
                offered = dynamic_model(self.env, model).search(safe_eval(domain, {"sample_type_id": surface_water.id}))
                self.assertEqual(offered, variant(self.lead_product))

    def test_line_form_follows_the_list(self):
        product = self._nodes(f"{LINE_FORM}//field[@name='product_id']")[0]
        self.assertEqual(
            literal_eval(assert_instance(product.get("options"), str)), {"no_create": True, "no_open": True}
        )
        sample = self._nodes(f"{LINE_FORM}//field[@name='sample_id']")[0]
        self.assertEqual(sample.get("readonly"), "1")
        self.assertTrue(literal_eval(assert_instance(sample.get("options"), str)).get("no_open"))
        for path in (
            f"{LINE_FORM}/group/group/field[@name='name']",
            f"{LINE_FORM}//label[@for='qty_delivered']",
            f"{LINE_FORM}//div[@name='delivered_qty']",
        ):
            with self.subTest(path=path):
                self.assertIn(self._nodes(path)[0].get("invisible"), HIDDEN)

    def test_form_shows_no_tax_included_switch(self):
        for field in self._nodes("//field[@name='document_tax_mode']"):
            with self.subTest(id=field.get("id")):
                self.assertIn(field.get("invisible"), HIDDEN)

    def test_notebook_leads_with_lines_collection_samples_and_revisions(self):
        pages = [page.get("name") for page in self._nodes("//notebook/page")]
        self.assertEqual(pages[:5], ["request_details", "order_lines", "sample_collection", "samples", "revisions"])

    def test_salesperson_sits_with_the_order_dates(self):
        self.assertTrue(self._nodes("//group[@name='order_details']/field[@name='user_id']"))
        self.assertFalse(self._nodes("//group[@name='sales_person']/field[@name='user_id']"))

    def test_line_without_a_product_has_no_tax(self):
        order = self.env[MODEL_SALE_ORDER].create({"partner_id": self.env.user.partner_id.id})
        line = self.env[MODEL_SALE_ORDER_LINE].create({"order_id": order.id, "name": "Empty line"})
        self.assertFalse(line.tax_ids)

    def test_order_lines_tab_edits_the_ordered_lines_only(self):
        self.assertFalse(self._nodes("//field[@name='order_line']"))
        self.assertEqual(len(self._nodes(LINES)), 1)
        for view in ("list", "kanban"):
            with self.subTest(view=view):
                add = self._nodes(f"{LINES}/{view}/control/create[@name='add_product_control']")[0]
                self.assertEqual(add.get("string"), "Add a parameter or package")

    def test_down_payments_move_to_the_payment_tab(self):
        order = self.sent_order()
        self.assertFalse(order.order_line.filtered("is_downpayment"))
        self.pay_advance(order)
        advance = order.sudo().invoice_ids.filtered(lambda invoice: invoice.invoice_kind == "advance")
        down_payments = order.order_line.filtered("is_downpayment")
        self.assertTrue(down_payments, "Verifying the payment adds Odoo's down payment lines.")

        self.assertEqual(order.product_line_ids, order.order_line - down_payments)
        self.assertEqual(order.downpayment_line_ids, down_payments.filtered(lambda line: not line.display_type))
        self.assertEqual(order.downpayment_line_ids.downpayment_invoice_id, advance)
        self.assertFalse(order.product_line_ids.downpayment_invoice_id)
        listed = self._nodes("//page[@name='payment']//field[@name='downpayment_line_ids']/list/field")
        self.assertEqual(
            [field.get("name") for field in listed], ["downpayment_invoice_id", "currency_id", "price_unit"]
        )

    def _total(self, form):
        totals = form.tax_totals
        assert isinstance(totals, dict)
        return totals["total_amount_currency"]

    def test_editing_the_ordered_lines_updates_the_totals(self):
        order = self.make_order(
            [(self.lead_product, 1)],
            status="claimed",
            user_id=self.sales.id,
            advance_method="bank_transfer",
        )
        order.expected_collection_date = fields.Date.today()
        with Form(order) as form:
            before = self._total(form)
            with assert_instance(form.product_line_ids, O2MProxy).edit(0) as line:
                line.product_uom_qty = 2
            self.assertGreater(self._total(form), before)

        self.assertEqual(order.order_line.product_uom_qty, 2)
        self.assertEqual(order.product_line_ids, order.order_line)

    def test_each_status_has_its_label(self):
        labels = {
            name: self._nodes("//div[hasclass('oe_title')]//div[field[@name=$name]]/span[1]", name=name)[0].text
            for name in ("customer_status", "quotation_follow_up")
        }
        self.assertEqual(labels, {"customer_status": "Customer sees", "quotation_follow_up": "Quotation"})

    def test_vietnamese_form_translates_its_headings_and_labels(self):
        arch = self.env[MODEL_SALE_ORDER].with_context(lang="vi_VN").get_view(view_type="form")["arch"]

        for text in ("Các khoản tạm ứng", "Chưa có thanh toán", "Khách hàng thấy", "Thêm chỉ tiêu hoặc gói dịch vụ"):
            with self.subTest(text=text):
                self.assertIn(text, arch)
        self.assertNotIn("Advance payments", arch)

    def test_payment_tab_shows_an_empty_state_before_payments(self):
        empty = self._nodes("//page[@name='payment']//div[hasclass('o_medilab_payment_empty')]")[0]
        invisible = empty.get("invisible") or ""
        for field in ("payment_request_ids", "recorded_payments_html", "downpayment_line_ids", "pending_amount"):
            with self.subTest(field=field):
                self.assertIn(field, invisible)
        recorded_empty = self._nodes("//page[@name='payment']//div[hasclass('o_medilab_recorded_payments_empty')]")[0]
        self.assertIn("recorded_payments_html", recorded_empty.get("invisible") or "")

    def test_customer_is_required_and_locked_after_confirmation(self):
        customer = self._nodes("//sheet//field[@name='customer_id']")[0]
        self.assertEqual(customer.get("required"), "(1) and order_can_edit")
        readonly = customer.get("readonly") or ""
        self.assertIn("state in ['cancel', 'sale']", readonly)
        self.assertIn("not order_can_edit", readonly)

    def _required_fields(self, order):
        """The order's own fields its form asks the user of the record to fill in."""
        arch = etree.fromstring(order.get_view(view_type="form")["arch"])
        nodes = arch.xpath("//sheet//field[@required][not(ancestor::field)]")
        assert isinstance(nodes, list)
        required = set()
        for node in nodes:
            assert isinstance(node, etree._Element)
            condition = node.get("required") or ""
            names = compile(condition, "required", "eval").co_names
            if safe_eval(condition, {name: order[name] for name in names}):
                required.add(node.get("name"))
        return required

    def test_an_order_waiting_for_a_salesperson_asks_for_nothing_before_it_is_claimed(self):
        order = self.make_order([(self.lead_product, 1)], status="submitted", delivery_method="email")
        self.assertFalse(order.expected_collection_date)
        self.assertFalse(order.delivery_address)

        self.assertFalse(self._required_fields(order.with_user(self.sales)))

    def test_a_claimed_order_can_be_worked_on_before_its_pickup_day_is_agreed(self):
        order = self.make_order([(self.lead_product, 1)], status="submitted")
        order.with_user(self.sales).action_claim()

        required = self._required_fields(order.with_user(self.sales))

        self.assertIn("customer_id", required)
        self.assertNotIn("expected_collection_date", required)

    def test_the_laboratory_answers_read_as_text_and_not_as_inputs(self):
        for name in ("can_perform_reason", "in_time_reason", "turnaround_missing", "unmarked_tests"):
            with self.subTest(field=name):
                node = self._nodes(f"//field[@name='{name}']")[0]
                self.assertIn(node.get("readonly"), (None, "1", "True"))

    def test_sales_cannot_edit_the_expected_return_date(self):
        committed = self._nodes("//sheet//field[@name='committed_date']")[0]
        self.assertIsNone(committed.get("placeholder"))
        self.assertIn(committed.get("readonly"), ("1", "True"))
