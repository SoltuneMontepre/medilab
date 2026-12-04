from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_portal_bell import REJECTION_REASON, seed_portal_bell
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_NOTIFICATION
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TEST_RESULT_REJECTED
from odoo.addons.sol_laboratory.constants.portal import DISPATCHES_PAGE, TEST_REPORTS_PAGE


@tagged("post_install", "-at_install")
class TestDemoPortalBell(TransactionCase):
    """demo.customer's bell has three unread notices and two seen, demo.subcontractor's a rejected result."""

    def bell(self, login):
        user = self.env["res.users"].search([("login", "=", login)])
        bell = self.env[MODEL_MAIL_NOTIFICATION]._portal_bell(user)
        if bell is None:
            self.fail(f"{login} has no bell.")
        return bell

    def test_the_customer_has_three_unread_notices_one_mandatory_and_two_seen(self):
        bell = self.bell("demo.customer")
        unread = bell["notices"][:3]

        self.assertEqual(bell["count"], 3)
        self.assertFalse(any(unread.mapped("portal_seen_at")))
        self.assertEqual(sum(unread.mapped("mail_message_id.subtype_id.mandatory")), 1)
        self.assertTrue(all(bell["notices"][3:5].mapped("portal_seen_at")))

    def test_the_customers_unread_notices_open_an_order_an_invoice_and_the_test_reports(self):
        unread = self.bell("demo.customer")["notices"][:3]
        order = self.env.ref("sol_demo.demo_sale_order_tracking_testing")
        invoice = self.env.ref("sol_demo.demo_sale_order_completed").invoice_ids[:1]

        self.assertEqual(
            [notice._portal_document_url() for notice in unread],
            [order.access_url, invoice.access_url, TEST_REPORTS_PAGE],
        )

    def test_the_subcontractor_has_one_unread_rejection_that_opens_its_dispatch(self):
        bell = self.bell("demo.subcontractor")
        dispatch = self.env.ref("sol_demo.demo_subcontract_dispatch_rejected_result")
        rejection = bell["notices"].filtered(
            lambda notice: notice.mail_message_id.subtype_id.code == EVENT_TEST_RESULT_REJECTED
        )

        self.assertTrue(rejection._portal_unread())
        self.assertEqual(rejection._portal_document_url(), f"{DISPATCHES_PAGE}/{dispatch.id}")
        result = self.env.ref("sol_demo.demo_test_result_subcontractor_rejected")
        self.assertEqual(result._approval_rejection_reason(), REJECTION_REASON)

    def test_seeding_again_changes_nothing(self):
        before = self.bell("demo.customer")

        seed_portal_bell(self.env)

        after = self.bell("demo.customer")
        self.assertEqual(after["count"], before["count"])
        self.assertEqual(after["notices"], before["notices"])
