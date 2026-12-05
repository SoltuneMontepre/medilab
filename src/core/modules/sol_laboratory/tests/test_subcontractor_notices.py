from freezegun import freeze_time

from odoo.tests import tagged

from .dispatch_case import DispatchCase
from odoo.addons.sol_laboratory.constants.jobs import DISPATCHES_OVERDUE_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_NOTIFICATION_PREFERENCE,
    MODEL_SCHEDULED_JOB,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    CHANNEL_EMAIL,
    EVENT_DISPATCH_OVERDUE,
    EVENT_DISPATCH_SENT,
    EVENT_DISPATCH_TEST_CANCELLED,
    EVENT_TEST_RESULT_REJECTED,
    SUBCONTRACTOR_EVENTS,
)

EVENTS = (EVENT_DISPATCH_SENT, EVENT_DISPATCH_TEST_CANCELLED, EVENT_DISPATCH_OVERDUE)


@tagged("post_install", "-at_install")
@freeze_time("2026-10-14")
class TestSubcontractorNotices(DispatchCase):
    """Northern's people, Nguyen Thi Lan and Tran Van Minh, are told when a dispatch is sent to Northern, when a test of
    it is cancelled and when its results are overdue; Southern's Le Thi Hoa is not. The dispatch is sent on 12 October
    with its results expected on 16 October."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.other_northern_user = cls.portal_user(cls.northern, "Tran Van Minh", "minh.tran")
        for user, email in (
            (cls.northern_user, "lan.nguyen@northern.example"),
            (cls.other_northern_user, "minh.tran@northern.example"),
            (cls.southern_user, "hoa.le@southern.example"),
        ):
            user.partner_id.email = email
        cls.northern_people = (cls.northern_user | cls.other_northern_user).partner_id

    def notices(self, dispatch, kind=""):
        return self.env[MODEL_MAIL_MESSAGE].search(
            [("notification_key", "=like", f"subcontract_dispatch:{dispatch.id}:{kind}%")]
        )

    def run_job(self, day):
        with freeze_time(day):
            self.env[MODEL_SCHEDULED_JOB]._run_key(DISPATCHES_OVERDUE_JOB)

    def emails(self, notice):
        return notice.notification_ids.mail_mail_id

    def test_the_subcontractor_events_can_be_turned_off(self):
        events = self.env[MODEL_MAIL_MESSAGE_SUBTYPE].search([("code", "in", EVENTS)])

        self.assertEqual(len(events), 3)
        self.assertFalse(any(events.mapped("mandatory")))

    def test_sending_a_dispatch_notifies_each_portal_user_of_its_subcontractor_once(self):
        dispatch = self.send_dispatch(self.outsource())
        dispatch._notify_sent()

        notice = self.notices(dispatch, "sent")
        self.assertEqual(len(notice), 1)
        self.assertEqual(notice.notification_key, f"subcontract_dispatch:{dispatch.id}:sent")
        self.assertEqual(notice.subject, f"Dispatch sent – {dispatch.code}")
        self.assertEqual(notice.notification_ids.res_partner_id, self.northern_people)
        self.assertEqual(len(self.emails(notice)), 2)
        body = str(notice.body)
        self.assertIn(dispatch.code, body)
        self.assertIn("1 sample test", body)
        self.assertIn("10/16/2026", body)

    def test_a_subcontractor_without_portal_users_gets_no_notice(self):
        dispatch = self.send_dispatch(self.outsource(way=self.coastal_way))

        self.assertFalse(self.notices(dispatch))

    def test_a_person_who_turned_the_email_off_gets_the_notice_without_email(self):
        event = self.env[MODEL_MAIL_MESSAGE_SUBTYPE]._event(EVENT_DISPATCH_SENT)
        self.env[MODEL_NOTIFICATION_PREFERENCE].with_user(self.northern_user).set_own(event, CHANNEL_EMAIL, False)

        dispatch = self.send_dispatch(self.outsource())

        notice = self.notices(dispatch, "sent")
        self.assertEqual(self.emails(notice).recipient_ids, self.other_northern_user.partner_id)

    def test_cancelling_a_test_of_a_sent_dispatch_notifies_its_lab_code_and_parameter(self):
        dispatch = self.send_dispatch(self.outsource())

        self.request.sudo().action_cancel()

        notice = self.notices(dispatch, "test_cancelled")
        self.assertEqual(notice.notification_key, f"subcontract_dispatch:{dispatch.id}:test_cancelled:{self.test.id}")
        self.assertEqual(notice.notification_ids.res_partner_id, self.northern_people)
        body = str(notice.body)
        self.assertIn(self.sample.code, body)
        self.assertIn(self.parameter.name, body)

    def test_cancelling_a_test_of_a_received_dispatch_notifies_the_subcontractor(self):
        dispatch = self.receive_dispatch(self.outsource())

        self.request.sudo().action_cancel()

        self.assertEqual(len(self.notices(dispatch, "test_cancelled")), 1)

    def test_removing_a_test_from_a_draft_dispatch_notifies_nobody(self):
        dispatch = self.outsource()

        self.request.sudo().action_cancel()

        self.assertFalse(self.notices(dispatch))

    def test_a_dispatch_overdue_for_several_days_gets_one_overdue_notice(self):
        dispatch = self.send_dispatch(self.outsource())

        self.run_job("2026-10-16")
        self.assertFalse(self.notices(dispatch, "overdue"))
        self.run_job("2026-10-17")
        self.run_job("2026-10-18")

        notice = self.notices(dispatch, "overdue")
        self.assertEqual(len(notice), 1)
        self.assertEqual(notice.notification_ids.res_partner_id, self.northern_people)
        self.assertIn("10/16/2026", str(notice.body))

    def test_a_received_dispatch_whose_results_came_back_is_not_overdue(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.enter_on_portal(dispatch, "0.008")

        self.run_job("2026-10-17")

        self.assertFalse(self.notices(dispatch, "overdue"))

    def test_a_rejected_result_past_the_expected_date_makes_the_dispatch_overdue(self):
        dispatch = self.receive_dispatch(self.outsource())
        result = self.enter_on_portal(dispatch, "0.008")
        self.run_job("2026-10-17")
        self.as_person(result, self.head).action_reject("The blank was contaminated; measure it again.")

        self.run_job("2026-10-18")

        self.assertEqual(len(self.notices(dispatch, "overdue")), 1)

    def test_no_subcontractor_notice_names_the_customer(self):
        dispatch = self.send_dispatch(self.outsource())
        self.request.sudo().action_cancel()
        self.run_job("2026-10-17")

        notices = self.notices(dispatch)
        self.assertEqual(len(notices), 3)
        texts = [
            *notices.mapped("body"),
            *notices.mapped("subject"),
            *notices.mapped("reader_body"),
            *self.emails(notices).mapped("body_html"),
            *self.emails(notices).mapped("subject"),
        ]
        for text in texts:
            for secret in (self.customer.name, self.sample.customer_sample_name, self.request.code):
                self.assertNotIn(secret, str(text or ""))

    def preferences(self, user=None):
        return self.env[MODEL_NOTIFICATION_PREFERENCE].with_user(user or self.northern_user)

    def test_the_preferences_list_the_subcontractor_events_with_the_rejection_locked(self):
        rows = self.preferences()._portal_subcontractor_rows()

        self.assertEqual([row["event"].code for row in rows], list(SUBCONTRACTOR_EVENTS))
        rejection = rows[-1]
        self.assertEqual(rejection["event"].code, EVENT_TEST_RESULT_REJECTED)
        self.assertTrue(rejection["mandatory"] and rejection["email"] and rejection["popup"])
        self.assertFalse(any(row["mandatory"] for row in rows[:-1]))

    def test_only_a_subcontractor_person_has_subcontractor_preferences(self):
        self.assertFalse(self.preferences(self.head.user_id)._portal_subcontractor_rows())

    def test_a_person_turns_a_channel_of_an_event_off_and_cannot_turn_off_the_rejection(self):
        self.preferences()._portal_save_subcontractor_choices({f"{EVENT_DISPATCH_SENT}:popup"})

        rows = {row["event"].code: row for row in self.preferences()._portal_subcontractor_rows()}
        self.assertFalse(rows[EVENT_DISPATCH_SENT]["email"])
        self.assertTrue(rows[EVENT_DISPATCH_SENT]["popup"])
        self.assertFalse(rows[EVENT_DISPATCH_OVERDUE]["email"] or rows[EVENT_DISPATCH_OVERDUE]["popup"])
        self.assertTrue(rows[EVENT_TEST_RESULT_REJECTED]["email"] and rows[EVENT_TEST_RESULT_REJECTED]["popup"])
        dispatch = self.send_dispatch(self.outsource())
        lan = self.notices(dispatch, "sent").notification_ids.filtered(
            lambda notification: notification.res_partner_id == self.northern_user.partner_id
        )
        self.assertFalse(lan.mail_mail_id)
        self.assertTrue(lan.portal_visible)
