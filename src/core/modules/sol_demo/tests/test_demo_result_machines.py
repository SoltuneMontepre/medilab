from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_results import _enter, _received_request, _test
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE


@tagged("post_install", "-at_install")
class TestDemoResultMachines(TransactionCase):
    """A demo result, seeded without a raw data file, is sent whichever machines are free when the demo is seeded."""

    def test_a_demo_result_is_not_booked_on_a_machine_that_requires_raw_data(self):
        tester = self.env.ref("sol_demo.demo_res_users_tester")
        lead = self.env.ref("sol_demo.demo_test_parameter_lead")
        kept = self.env.ref("sol_demo.demo_machine_aas_3")
        self.env[MODEL_MACHINE].search([("id", "!=", kept.id)]).raw_data_required = True
        request = _received_request(
            self.env,
            self.env.ref("sol_demo.demo_customer_an_phu"),
            [("Nước khoáng, lô thử máy", (lead,))],
            committed_date=fields.Date.today() + timedelta(days=7),
        )

        result = _enter(self.env, tester, _test(request.sample_ids, lead), value=0.004, conclusion="pass")

        self.assertFalse(result.machine_id.raw_data_required)
        result.with_user(tester).action_sign()
        self.assertNotEqual(result.status, "none")
