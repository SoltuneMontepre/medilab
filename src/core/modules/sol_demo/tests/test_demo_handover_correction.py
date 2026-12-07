from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_SAMPLE, MODEL_TASK
from odoo.addons.sol_laboratory.services.model_lookup import reference_as


@tagged("post_install", "-at_install")
class TestDemoHandoverCorrection(TransactionCase):
    """The demo trip whose signed handover record the customer signed a correction of, and the insufficient sample the
    demo head of department may ask for again."""

    def test_the_trip_not_yet_arrived_opens_the_signed_correction_which_replaces_the_corrected_record(self):
        corrected = reference_as(self.env[MODEL_HANDOVER_RECORD], "sol_demo.demo_handover_record_corrected")
        correction = reference_as(self.env[MODEL_HANDOVER_RECORD], "sol_demo.demo_handover_record_correction")
        task = reference_as(self.env[MODEL_TASK], "sol_demo.demo_task_sample_collection_corrected")
        staff = self.env.ref("sol_demo.demo_res_users_sample_delivery_staff")

        self.assertEqual((corrected.status, correction.status), ("signed", "signed"))
        self.assertEqual(correction.corrected_record_id, corrected)
        self.assertEqual(task._trip_record(), correction)
        self.assertEqual(task._signed_lines().record_id, correction)
        self.assertFalse(corrected.with_user(staff).can_correct)
        self.assertTrue(correction.with_user(staff).can_correct)

    def test_the_head_of_department_may_ask_for_the_short_sample_again(self):
        sample = reference_as(self.env[MODEL_SAMPLE], "sol_demo.demo_sample_reception_short")
        head = self.env.ref("sol_demo.demo_res_users_head_of_department")
        staff = self.env.ref("sol_demo.demo_res_users_sample_delivery_staff")

        self.assertEqual(sample.status, "on_hold")
        self.assertTrue(sample.with_user(head).can_collect_again)
        self.assertFalse(sample.with_user(staff).can_collect_again)
