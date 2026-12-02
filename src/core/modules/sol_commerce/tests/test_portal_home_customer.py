import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.fields import Command
from odoo.tests import tagged

from .portal_case import PASSWORD, PortalCase
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER
from odoo.addons.sol_laboratory.constants.notifications import VIETNAM_ZONE
from odoo.addons.sol_laboratory.services.record_id import persisted_id

ACTIONS = "//div[@id='medilab_home_actions']/div[contains(@class, 'o_medilab_home_action')]"
FIGURES = "//a[contains(@class, 'o_medilab_home_figure')]"
RECENT_ORDERS = "//table[@id='medilab_home_orders']/tbody/tr"


@tagged("post_install", "-at_install")
class TestPortalHomeCustomer(PortalCase):
    """A customer's portal home: the documents waiting for them, their latest orders, their figures and whom to
    contact, from their own documents only."""

    def actions(self, tree, kind=None):
        rows = f"{ACTIONS}[contains(@class, 'o_medilab_home_action_{kind}')]" if kind else ACTIONS
        return self.find(tree, rows)

    def figure(self, tree, url):
        return "".join(
            self.texts(tree, f"{FIGURES}[@href='{url}']//*[contains(@class, 'o_medilab_home_figure_value')]//text()")
        )

    def links(self, row):
        return self.texts(row, ".//a/@href")

    def balance_order(self):
        """A confirmed order with a 30 % advance paid, whose balance is still open."""
        order = self.make_quotable_order()
        order.write({"advance_mode": "percentage", "advance_value": 30})
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        order.with_user(self.sales).action_confirm_order()
        return order

    def overdue_invoice(self):
        yesterday = datetime.now(ZoneInfo(VIETNAM_ZONE)).date() - timedelta(days=1)
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_kind": "final",
                "invoice_date": yesterday - timedelta(days=30),
                "invoice_payment_term_id": False,
                "invoice_line_ids": [
                    Command.create({"name": "Lead (Pb)", "quantity": 1, "price_unit": 500_000, "tax_ids": []})
                ],
            }
        )
        invoice.invoice_date_due = yesterday
        invoice.action_post()
        return invoice

    def other_customer_user(self):
        partner = self.env["res.partner"].create({"name": "Cong ty Xanh", "is_company": True})
        self.env[MODEL_CUSTOMER].create({"partner_id": partner.id})
        contact = self.env["res.partner"].create({"name": "Tran Van Binh", "parent_id": partner.id})
        return (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": contact.name,
                    "login": "portal.binh",
                    "partner_id": contact.id,
                    "password": PASSWORD,
                    "group_ids": [Command.set([persisted_id(self.env.ref("base.group_portal"))])],
                }
            )
        )

    def test_a_customer_with_nothing_to_do_is_told_so(self):
        tree = self.tree("/my")

        self.assertTrue(self.find(tree, "//*[@id='medilab_home_no_action']"))
        self.assertFalse(self.actions(tree))
        self.assertEqual(self.figure(tree, "/orders"), "0")
        self.assertFalse(self.find(tree, RECENT_ORDERS))

    def test_the_figures_replace_the_document_cards_and_open_their_pages(self):
        self.make_order([(self.lead_product, 1)], status="submitted")
        tree = self.tree("/my")

        self.assertEqual(
            self.texts(tree, f"{FIGURES}/@href"), ["/orders", "/my/test-reports", "/my/invoices", "/support"]
        )
        self.assertEqual(
            self.texts(tree, "//a[contains(@class, 'o_medilab_home_card')]/@href"), self.texts(tree, f"{FIGURES}/@href")
        )
        self.assertEqual(self.figure(tree, "/orders"), "1")

    def test_a_sent_quotation_waits_for_acceptance_until_its_deadline(self):
        order = self.sent_order()

        [row] = self.actions(self.tree("/my"), "quotation")
        self.assertIn(order._latest_quotation().code, row.text_content())
        self.assertIn("Quotation deadline", row.text_content())
        self.assertEqual(self.links(row), [f"/orders/{order.id}/quotation"])

        order.payment_deadline = fields.Datetime.now() - timedelta(hours=1)
        self.assertFalse(self.actions(self.tree("/my"), "quotation"))

    def test_an_open_balance_is_to_pay_and_counts_as_still_owed(self):
        order = self.balance_order()
        balance = order.sudo().payment_request_id

        tree = self.tree("/my")
        [row] = self.actions(tree, "payment")
        self.assertEqual(self.links(row), [f"/orders/{order.id}#medilab_payment_request"])
        self.assertEqual(re.sub(r"\D", "", self.figure(tree, "/my/invoices")), str(int(balance.remaining_amount)))

    def test_an_overdue_invoice_comes_first_instead_of_the_warning(self):
        self.sent_order()
        invoice = self.overdue_invoice()

        tree = self.tree("/my")
        first = self.actions(tree)[0]
        self.assertIn("o_medilab_home_action_invoice", first.get("class"))
        self.assertIn("Overdue", first.text_content())
        self.assertEqual(self.links(first), [f"/my/invoices/{invoice.id}"])
        self.assertFalse(self.find(tree, "//a[contains(@class, 'alert')][contains(@href, '/my/invoices')]"))
        self.assertEqual(re.sub(r"\D", "", self.figure(tree, "/my/invoices")), "500000")

    def test_more_than_two_documents_of_a_kind_are_folded(self):
        orders = [self.sent_order() for _index in range(3)]

        rows = self.actions(self.tree("/my"), "quotation")
        self.assertEqual(len(rows), len(orders))
        self.assertEqual(["o_medilab_home_folded" in row.get("class") for row in rows], [False, False, True])

    def test_recent_orders_show_the_latest_five_with_their_status(self):
        orders = [self.make_order([(self.lead_product, 1)], status="submitted") for _index in range(6)]

        tree = self.tree("/my")
        rows = self.find(tree, RECENT_ORDERS)
        self.assertEqual(len(rows), 5)
        self.assertEqual(self.links(rows[0]), [f"/orders/{orders[-1].id}"])
        self.assertTrue(self.find(rows[0], ".//span[contains(@class, 'badge')]"))
        self.assertIn("/orders", self.texts(tree, "//section[@aria-labelledby='medilab_home_orders_title']//a/@href"))

    def test_the_profile_names_the_customer_code_and_the_salesperson(self):
        self.sent_order()

        tree = self.tree("/my")
        self.assertIn(self.customer_record.code, tree.text_content())
        self.assertIn(self.sales.name, self.find(tree, "//*[@id='medilab_home_salesperson']")[0].text_content())

    def test_another_customer_sees_none_of_these_documents(self):
        self.sent_order()
        self.balance_order()
        self.overdue_invoice()
        self.authenticate(self.other_customer_user().login, PASSWORD)

        tree = self.tree("/my")
        self.assertFalse(self.actions(tree))
        self.assertFalse(self.find(tree, RECENT_ORDERS))
        self.assertFalse(self.find(tree, "//*[@id='medilab_home_salesperson']"))
        self.assertEqual(self.figure(tree, "/orders"), "0")
        self.assertEqual(re.sub(r"\D", "", self.figure(tree, "/my/invoices")), "0")
