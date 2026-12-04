from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_dispatch_notices import seed_dispatch_notices
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_MAIL_NOTIFICATION


@tagged("post_install", "-at_install")
class TestDemoDispatchNotices(TransactionCase):
    def notices(self, dispatch, kind):
        return self.env[MODEL_MAIL_MESSAGE].search(
            [("notification_key", "=", f"subcontract_dispatch:{dispatch.id}:{kind}")]
        )

    def test_the_subcontractor_has_the_notice_of_a_sent_dispatch(self):
        dispatch = self.env.ref("sol_demo.demo_subcontract_dispatch_courier")
        subcontractor = self.env.ref("sol_demo.demo_res_users_subcontractor").partner_id

        self.assertIn(subcontractor, self.notices(dispatch, "sent").notification_ids.res_partner_id)

    def test_an_overdue_dispatch_has_its_overdue_notice(self):
        dispatch = self.env.ref("sol_demo.demo_subcontract_dispatch_overdue")
        subcontractor = self.env.ref("sol_demo.demo_res_users_subcontractor").partner_id

        self.assertEqual(dispatch.status, "sent")
        self.assertTrue(dispatch._is_overdue())
        self.assertIn(subcontractor, self.notices(dispatch, "overdue").notification_ids.res_partner_id)

    def test_a_cancelled_test_of_a_sent_dispatch_has_its_notice(self):
        dispatch = self.env.ref("sol_demo.demo_subcontract_dispatch_test_cancelled")
        subcontractor = self.env.ref("sol_demo.demo_res_users_subcontractor").partner_id
        test = dispatch.sample_test_ids

        self.assertEqual(dispatch.status, "sent")
        self.assertEqual(test.status, "cancelled")
        self.assertIn(
            subcontractor, self.notices(dispatch, f"test_cancelled:{test.id}").notification_ids.res_partner_id
        )

    def test_the_subcontractors_bell_shows_these_notices_and_the_rejection_unread(self):
        person = self.env.ref("sol_demo.demo_res_users_subcontractor")
        notices = self.env[MODEL_MAIL_NOTIFICATION].sudo()
        cancelled = self.env.ref("sol_demo.demo_subcontract_dispatch_test_cancelled")
        keys = {
            f"subcontract_dispatch:{cancelled.id}:sent",
            f"subcontract_dispatch:{self.env.ref('sol_demo.demo_subcontract_dispatch_overdue').id}:overdue",
            f"subcontract_dispatch:{cancelled.id}:test_cancelled:{cancelled.sample_test_ids.id}",
            f"test_result:{self.env.ref('sol_demo.demo_test_result_subcontractor_rejected').id}:rejected",
        }

        unread = notices.search(notices._portal_unread_domain(person))

        self.assertEqual(set(unread.mapped("mail_message_id.notification_key")), keys)

    def test_seeding_again_adds_nothing(self):
        dispatch = self.env.ref("sol_demo.demo_subcontract_dispatch_overdue")
        before = self.env[MODEL_MAIL_MESSAGE].search_count([("notification_key", "like", "subcontract_dispatch:%")])

        seed_dispatch_notices(self.env)

        self.assertEqual(self.env.ref("sol_demo.demo_subcontract_dispatch_overdue"), dispatch)
        after = self.env[MODEL_MAIL_MESSAGE].search_count([("notification_key", "like", "subcontract_dispatch:%")])
        self.assertEqual(after, before)
