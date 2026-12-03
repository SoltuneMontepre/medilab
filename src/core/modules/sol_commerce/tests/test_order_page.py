from datetime import date, datetime

from odoo.tests import tagged
from odoo.tools.misc import format_date

from .portal_case import PortalCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.notifications import VIETNAM_ZONE


@tagged("post_install", "-at_install")
class TestOrderPage(PortalCase):
    """The order page asks before cancelling, keeps its actions in one row and shows the order's dates."""

    def test_cancel_asks_for_confirmation_first(self):
        order = self.make_order([(self.lead_product, 1)], status="submitted")

        tree = self.tree(f"/orders/{order.id}")

        cancel = self.find(tree, f"//form[@action='/orders/{order.id}/cancel']")
        self.assertEqual(len(cancel), 1)
        dialog = self.find(cancel[0], "ancestor::div[contains(concat(' ', @class, ' '), ' modal ')]")
        self.assertEqual(len(dialog), 1, "The cancel form is not inside a confirmation dialog.")
        self.assertIn("cannot be undone", dialog[0].text_content())
        opener = self.find(tree, f"//button[@type='button'][@data-bs-target='#{dialog[0].get('id')}']")
        self.assertTrue(opener, "No button opens the confirmation dialog.")
        self.assertEqual(order.order_status, "submitted")

    def test_the_actions_sit_in_one_row(self):
        order = self.make_order([(self.lead_product, 1)], status="submitted")

        actions = self.find(self.tree(f"/orders/{order.id}"), "//div[@id='order_actions']")

        self.assertEqual(len(actions), 1)
        self.assertIn("d-flex", (actions[0].get("class") or ""))
        self.assertTrue(self.find(actions[0], ".//button[@data-bs-toggle='modal']"))
        self.assertTrue(self.find(actions[0], f".//form[@action='/orders/{order.id}/reorder']"))

    def test_the_page_shows_when_the_order_was_submitted_and_its_deadline(self):
        # The customer reads the days in their time zone: 17:30 UTC is already the next day in Vietnam.
        self.portal.tz = VIETNAM_ZONE
        order = self.sent_order()
        order.write({"submitted_at": datetime(2026, 12, 1, 17, 30), "payment_deadline": datetime(2026, 12, 4, 17, 30)})

        text = self.find(self.tree(f"/orders/{order.id}"), "//dl[@id='order_dates']")[0].text_content()

        self.assertIn("Submitted", text)
        self.assertIn(format_date(self.env, date(2026, 12, 2)), text)
        self.assertIn("Quotation deadline", text)
        self.assertIn(format_date(self.env, date(2026, 12, 5)), text)

    def dates(self, order):
        return self.find(self.tree(f"/orders/{order.id}"), "//dl[@id='order_dates']")[0].text_content()

    def test_a_reordered_draft_shows_no_expected_return_date_until_the_quotation_is_sent(self):
        sent = self.sent_order()
        self.assertIn("Expected return date", self.dates(sent))

        self.post(f"/orders/{sent.id}/reorder", f"/orders/{sent.id}")
        draft = sent.search([("reordered_from_id", "=", sent.id)])

        # The draft's return date is only an estimate, which the cart does not show either.
        self.assertTrue(draft.committed_date)
        self.assertNotIn("Expected return date", self.dates(draft))

    def test_quotation_action_sits_with_the_grouped_actions(self):
        order = self.sent_order()

        tree = self.tree(f"/orders/{order.id}")

        actions = self.find(tree, "//div[@id='order_actions']")[0]
        quotation_links = self.find(actions, f".//a[@href='/orders/{order.id}/quotation']")
        self.assertEqual(len(quotation_links), 1)
        self.assertIn("btn-primary", (quotation_links[0].get("class") or ""))

    def test_cancellation_request_shows_its_selection_label(self):
        order = self.make_order([(self.lead_product, 1)], status="confirmed", user_id=self.sales.id)
        order.with_user(self.portal).action_request_cancellation("Wrong sample")

        page = self.page(f"/orders/{order.id}")

        self.assertIn("Requested", page)
        self.assertNotIn("Cancellation: requested", page)

    def test_order_summary_shows_collection_details_and_salesperson(self):
        order = self.make_order(
            [(self.lead_product, 1)],
            status="claimed",
            user_id=self.sales.id,
            collection_method="pickup",
            collection_address="12 Le Loi",
        )

        page = self.page(f"/orders/{order.id}")

        self.assertIn("12 Le Loi", page)
        self.assertIn(self.sales.name, page)

    def test_order_sidebar_links_posted_invoices_and_issued_reports(self):
        order = self.make_confirmed_order()
        invoice = order._draft_final_invoice()
        invoice.action_post()
        report = self.env[MODEL_TEST_REPORT].create(
            {
                "code": "00001.2612/KQ-VTT",
                "request_id": order.test_request_id.id,
                "status": "issued",
                "language": "vi",
                "issued_at": datetime(2026, 12, 3, 9, 0),
            }
        )

        tree = self.tree(f"/orders/{order.id}")

        self.assertTrue(self.find(tree, f"//a[@href='/my/invoices/{invoice.id}']"))
        self.assertTrue(self.find(tree, f"//a[@href='/my/test-reports/{report.id}/download']"))
