from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_outsourcing_showcase import DRAFT_RESULT, SHOWCASE_REQUEST
from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_METHOD,
    MODEL_RES_USERS,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# The demo users whose Send to Subcontractor button the request shows or hides, by the end of their xml id.
PEOPLE = ("head_of_department", "head_of_microbiology", "lab_head", "tester")
# Who may send each test of the request to a subcontractor, by the end of the test's xml id.
SENDERS = {
    "lead_assigned": {"head_of_department", "lab_head"},
    "lead_with_result": set(),
    "coliforms": {"head_of_microbiology", "lab_head"},
    "cadmium_delivering": {"head_of_department", "lab_head"},
}
# The subcontracted way with the method each test was accepted on, by the end of the test's xml id.
WAYS = {
    "lead_assigned": "lead_aas_subcontracted",
    "lead_with_result": "lead_aas_subcontracted",
    "coliforms": "coliforms_subcontracted",
    "cadmium_delivering": "cadmium_subcontracted",
}
REASON = "Máy AAS đang hiệu chuẩn lại, khách hàng cần kết quả trước hạn."


@tagged("post_install", "-at_install")
class TestDemoOutsourcingShowcase(TransactionCase):
    """The demo test request whose Tests tab shows each rule of Send to Subcontractor."""

    def showcase_test(self, key):
        return reference_as(self.env[MODEL_SAMPLE_TEST], f"sol_demo.demo_sample_test_outsourcing_{key}")

    def user(self, person):
        return reference_as(self.env[MODEL_RES_USERS], f"sol_demo.demo_res_users_{person}")

    def department(self, name):
        return reference_as(self.env[MODEL_DEPARTMENT], f"sol_demo.demo_hr_department_{name}")

    def test_each_test_offers_outsourcing_to_the_people_its_rule_names(self):
        for key, senders in SENDERS.items():
            test = self.showcase_test(key)
            for person in PEOPLE:
                with self.subTest(test=key, person=person):
                    self.assertEqual(test.with_user(self.user(person)).can_outsource, person in senders)

    def test_the_tests_stand_where_their_rules_need_them(self):
        request = reference_as(self.env[MODEL_TEST_REQUEST], SHOWCASE_REQUEST)
        chemistry = self.department("chemistry")
        microbiology = self.department("microbiology")
        draft = reference_as(self.env[MODEL_TEST_RESULT], DRAFT_RESULT)

        self.assertEqual(request.customer_id, self.env.ref("sol_demo.demo_customer_nuoc_sach"))
        self.assertEqual(
            request.sample_ids.test_ids, self.env[MODEL_SAMPLE_TEST].union(*map(self.showcase_test, SENDERS))
        )
        for key, way in WAYS.items():
            test = self.showcase_test(key)
            with self.subTest(test=key):
                self.assertFalse(test.outsourcing_suggested)
                self.assertEqual(
                    test.outsourcing_method_ids,
                    reference_as(self.env[MODEL_PARAMETER_METHOD], f"sol_demo.demo_parameter_method_{way}"),
                )
        assigned = self.showcase_test("lead_assigned")
        self.assertEqual(assigned.status, "assigned")
        self.assertEqual(assigned._testing_task().department_id, chemistry)
        self.assertFalse(assigned.result_ids)
        self.assertEqual(draft.sample_test_id, self.showcase_test("lead_with_result"))
        self.assertEqual(draft.status, STATE_NONE)
        coliforms = self.showcase_test("coliforms")
        self.assertEqual(coliforms.status, "assigned")
        self.assertEqual(coliforms._testing_task().department_id, microbiology)
        delivering = self.showcase_test("cadmium_delivering")
        self.assertEqual(delivering.status, "waiting")
        self.assertFalse(delivering._testing_task())
        self.assertEqual(delivering.sample_id.handover_ids.department_id, chemistry)
        self.assertEqual(delivering.sample_id.handover_ids.status, "delivering")

    def test_the_head_of_chemistry_sends_the_assigned_lead_test_to_phuong_bac(self):
        test = self.showcase_test("lead_assigned")
        way = reference_as(self.env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_lead_aas_subcontracted")

        dispatch = test.with_user(self.user("head_of_department"))._outsource_now(way, REASON)

        self.assertEqual(test.status, "outsourced")
        self.assertEqual(dispatch.status, "draft")
        self.assertIn(test, dispatch.sample_test_ids)

    def test_the_head_of_chemistry_sends_the_cadmium_test_before_chemistry_received_it(self):
        test = self.showcase_test("cadmium_delivering")
        way = reference_as(self.env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_cadmium_subcontracted")

        with self.assertRaisesRegex(UserError, "Only the department testing"):
            test.with_user(self.user("head_of_microbiology"))._outsource_now(way, REASON)
        test.with_user(self.user("head_of_department"))._outsource_now(way, REASON)

        self.assertEqual(test.status, "outsourced")
        self.assertFalse(test._testing_task())

    def test_nobody_sends_the_lead_test_with_a_result_nor_chemistry_the_coliforms_test(self):
        lead = reference_as(self.env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_lead_aas_subcontracted")
        coliforms = reference_as(
            self.env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_coliforms_subcontracted"
        )

        with self.assertRaisesRegex(UserError, "already has a result"):
            self.showcase_test("lead_with_result").with_user(self.user("lab_head"))._outsource_now(lead, REASON)
        with self.assertRaisesRegex(UserError, "Only the department testing"):
            self.showcase_test("coliforms").with_user(self.user("head_of_department"))._outsource_now(coliforms, REASON)
