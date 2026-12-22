from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from odoo.addons.sol_laboratory.constants.models import MODEL_OPERATIONS_BOARD, MODEL_TASK
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestChangeRequestDashboard(ChangeRequestCase):
    """The operations board and the task dashboard link the change requests waiting for the current person's
    approval."""

    def waiting(self, person):
        return self.as_person(self.env[MODEL_TASK], person).get_dashboard_data()["to_approve"]["change_requests"]

    def test_a_requested_change_request_waits_only_for_the_lab_head_who_signs_it(self):
        self.complete()
        report = self.report()
        self.sign(report)
        # Reads and signs change requests, but holds no level of the report's change-request chain.
        reader = self.create_person(
            "Bui Van Khoa", login="khoa.bui", permissions=("change_request.read.all", "change_request.sign.all")
        )
        request = self.raise_on(
            report,
            person=self.courier,
            change="Reissue the report with the customer's new registered name.",
            reason="The customer changed its business registration.",
        )

        self.assertEqual(self.waiting(self.lab_head), [request.id])
        board = self.as_person(self.env[MODEL_OPERATIONS_BOARD], self.lab_head)._work_counts()
        self.assertEqual(assert_instance(board["approvals"], dict)["change_requests"], [request.id])
        self.assertEqual(self.waiting(reader), [])
        self.assertEqual(self.waiting(self.courier), [])

        self.sign(request)

        self.assertEqual(self.waiting(self.lab_head), [])
