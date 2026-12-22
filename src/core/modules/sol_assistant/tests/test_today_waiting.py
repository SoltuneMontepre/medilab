from odoo.tests import tagged

from odoo.addons.sol_assistant.operations.today import read_today
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.change_request_case import ChangeRequestCase


@tagged("post_install", "-at_install")
class TodayWaitingTest(ChangeRequestCase):
    """The assistant's read of the day counts each document waiting for the person's approval or signature once."""

    def test_a_change_request_waiting_for_the_lab_head_is_counted_once(self):
        self.complete()
        report = self.report()
        self.sign(report)
        self.raise_on(
            report,
            person=self.courier,
            change="Reissue the report with the customer's new registered name.",
            reason="The customer changed its business registration.",
        )

        today = read_today(self.env(user=self.lab_head.user_id), {})

        self.assertEqual(assert_instance(today["waiting_for_signature"], dict)["change_requests"], 1)
        self.assertNotIn("change_requests", assert_instance(today["waiting_for_approval"], dict))
