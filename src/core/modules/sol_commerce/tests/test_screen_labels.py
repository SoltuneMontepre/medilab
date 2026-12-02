from datetime import date

from lxml import etree

from odoo.tests import TransactionCase, tagged
from odoo.tools import format_date

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_PAYMENT,
    MODEL_PAYMENT_TRANSACTION,
    MODEL_RATING,
    MODEL_RECONCILIATION_DAY,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


def nodes(arch, path):
    return [assert_instance(node, etree._Element) for node in assert_instance(arch.xpath(path), list)]


@tagged("post_install", "-at_install")
class TestScreenLabels(TransactionCase):
    """Screens name their records and columns in words, never by technical names."""

    def arch(self, model, view_type, view_id=None):
        return etree.fromstring(self.env[model].get_view(view_id, view_type)["arch"])

    def test_a_reconciliation_day_is_titled_by_its_date(self):
        day = self.env[MODEL_RECONCILIATION_DAY].create({"day": date(2026, 11, 30)})

        self.assertEqual(day.display_name, format_date(self.env, date(2026, 11, 30)))

    def test_reconciliation_transfers_show_their_currency(self):
        arch = self.arch(MODEL_RECONCILIATION_DAY, "form")

        self.assertTrue(nodes(arch, "//field[@name='transaction_ids']/list/field[@name='currency_id']"))

    def test_payos_fields_are_named_payos(self):
        fields = self.env[MODEL_PAYMENT_TRANSACTION]._fields
        labels = [fields[name].string or "" for name in fields if name.startswith("payos_")]

        self.assertTrue(labels)
        self.assertTrue(all(label.startswith("PayOS ") for label in labels), labels)

    def test_the_payments_list_calls_the_state_status(self):
        arch = self.arch(MODEL_ACCOUNT_PAYMENT, "list")

        self.assertEqual([node.get("string") for node in nodes(arch, "//field[@name='state']")], ["Status"])

    def test_order_feedback_lists_order_salesperson_and_customer(self):
        action = self.env.ref("sol_commerce.action_medilab_order_feedback")
        list_view = action.view_ids.filtered(lambda view: view.view_mode == "list").view_id
        arch = self.arch(MODEL_RATING, "list", list_view.id)

        names = [(node.get("name"), node.get("string")) for node in nodes(arch, "//field")]
        self.assertEqual(
            names,
            [
                ("res_name", "Order"),
                ("rated_partner_id", "Salesperson"),
                ("partner_id", None),
                ("rating_text", None),
                ("feedback", None),
                ("create_date", "Date"),
            ],
        )

    def test_cancelling_an_order_asks_with_plain_answers(self):
        arch = self.arch(MODEL_SALE_ORDER, "form", self.env.ref("sale.view_order_form").id)

        [button] = nodes(arch, "//button[@name='action_sales_cancel']")
        self.assertEqual((button.get("confirm-label"), button.get("cancel-label")), ("Cancel order", "No"))

    def test_the_settings_show_the_module_icon(self):
        arch = self.arch(MODEL_RES_CONFIG_SETTINGS, "form")

        [app] = nodes(arch, "//app[@name='sol_commerce']")
        self.assertEqual(app.get("logo"), "/sol_commerce/static/description/icon.svg")
