from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_demo.demo_sample_portions import SPLIT_SAMPLES
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_SAMPLE,
    MODEL_SAMPLE_PORTION,
    MODEL_TEST_PARAMETER,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_LABEL_REPORT
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.77.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestDemoSamplePortions(TransactionCase):
    def three_portion_sample(self):
        return reference_as(self.env[MODEL_SAMPLE], "sol_demo.demo_sample_portions_three")

    def test_demo_portions_keep_the_vietnamese_of_their_sampling_requirement(self):
        portions = self.env[MODEL_SAMPLE_PORTION]
        for name in SPLIT_SAMPLES:
            portions |= reference_as(self.env[MODEL_SAMPLE], f"sol_demo.demo_sample_{name}").portion_ids
        stated = portions.filtered("container_type")
        self.assertTrue(stated)
        for portion in stated:
            for field_name in ("container_type", "preservation"):
                self.assertNotEqual(
                    portion.with_context(lang="vi_VN")[field_name],
                    portion.with_context(lang="en_US")[field_name],
                    f"{portion.code} {field_name}",
                )

    def test_every_demo_sample_with_portions_prints_its_labels(self):
        samples = self.env[MODEL_SAMPLE_PORTION].search([]).sample_id
        self.assertGreaterEqual(len(samples), len(SPLIT_SAMPLES))
        for sample in samples:
            with self.subTest(sample=sample.code):
                portions = sample.portion_ids
                self.assertTrue(sample.label_ready)

                html, _kind = self.env["ir.actions.report"]._render_qweb_html(SAMPLE_LABEL_REPORT, sample.ids)

                for code in [sample.code, *portions.mapped("code")]:
                    self.assertIn(code, html.decode())
                self.assertEqual(sample.portion_ids, portions)

    def test_the_domestic_water_sample_waits_for_its_handover_in_three_portions(self):
        sample = self.three_portion_sample()
        departments = self.env[MODEL_DEPARTMENT]
        chemistry = reference_as(departments, "sol_demo.demo_hr_department_chemistry")
        microbiology = reference_as(departments, "sol_demo.demo_hr_department_microbiology")
        parameters = self.env[MODEL_TEST_PARAMETER]
        lead = reference_as(parameters, "sol_demo.demo_test_parameter_lead")
        ph = reference_as(parameters, "sol_demo.demo_test_parameter_ph")
        coliforms = reference_as(parameters, "sol_demo.demo_test_parameter_coliforms")

        self.assertEqual(sample.status, "received")
        self.assertTrue(sample.label_printed_at)
        self.assertFalse(sample.handover_ids)
        self.assertEqual(sample._departments_to_hand_over(), chemistry | microbiology)
        self.assertEqual(sample.portion_ids.mapped("code"), [f"{sample.code}-{number}" for number in (1, 2, 3)])
        self.assertEqual(
            {(portion.department_id, portion.amount, portion.test_ids.parameter_id) for portion in sample.portion_ids},
            {(chemistry, 500, lead), (chemistry, 100, ph), (microbiology, 250, coliforms)},
        )
        # Chemistry's portions differ in how they are preserved, which is why it gets two.
        preserved = sample.portion_ids.filtered(lambda portion: portion.department_id == chemistry).mapped(
            "preservation"
        )
        self.assertEqual(len(set(preserved)), 2)

    def test_upgrade_splits_the_sample_and_orders_its_request_once(self):
        sample = self.three_portion_sample()
        request = sample.request_id
        orders = self.env[MODEL_SALE_ORDER]
        created_since = self.env[MODEL_TEST_REQUEST].create({"customer_id": request.customer_id.id})
        self.env.flush_all()
        # As the data files leave them on a database installed before the sample existed.
        self.env.cr.execute("DELETE FROM medilab_sample_portion WHERE sample_id = %s", (sample.id,))
        self.env.cr.execute("UPDATE sale_order SET test_request_id = NULL WHERE test_request_id = %s", (request.id,))
        self.env.invalidate_all()
        self.assertFalse(sample.portion_ids)

        self.assertTrue(POST_MIGRATE.is_file(), "The demo portions upgrade migration must exist.")
        migration = load_script(str(POST_MIGRATE), "demo_portions_post")
        for _run in range(2):
            migration.migrate(self.env.cr, "20.0.1.76.0")
            self.env.invalidate_all()

        self.assertEqual(len(sample.portion_ids), 3)
        self.assertEqual(orders.search_count([("test_request_id", "=", request.id)]), 1)
        self.assertFalse(orders.search_count([("test_request_id", "=", created_since.id)]))
