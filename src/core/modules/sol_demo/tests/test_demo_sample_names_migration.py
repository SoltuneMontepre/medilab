from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

PRE_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.56.0" / "pre-migrate.py"
EARLIER_VERSION = "20.0.1.55.0"
VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestDemoSampleNamesMigration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(VIETNAMESE)
        cls.script = load_script(str(PRE_MIGRATE), "demo_sample_names_pre")

    def _name_as_before(self, sample, name):
        self.env.cr.execute(
            "UPDATE medilab_sample SET customer_sample_name = jsonb_build_object('en_US', %s::text, %s, %s::text) "
            "WHERE id = %s",
            (name, VIETNAMESE, name, sample.id),
        )
        self.env.invalidate_all()

    def _migrate(self):
        self.script.migrate(self.env.cr, EARLIER_VERSION)
        self.env.invalidate_all()

    def test_upgrade_names_a_branded_product_in_every_language(self):
        sample = reference_as(self.env[MODEL_SAMPLE], "sol_demo.demo_sample_bottled_water_paid")
        old, new = self.script.XML_SAMPLES["demo_sample_bottled_water_paid"]
        self._name_as_before(sample, old)

        self._migrate()

        self.assertEqual(sample.customer_sample_name, new)
        self.assertEqual(sample.with_context(lang=VIETNAMESE).customer_sample_name, new)

    def test_upgrade_tells_samples_of_the_same_old_name_apart_by_their_xml_id(self):
        due_soon = reference_as(self.env[MODEL_SAMPLE], "sol_demo.demo_sample_lead_due_soon")
        due_date = reference_as(self.env[MODEL_SAMPLE], "sol_demo.demo_sample_due_date")
        for sample in (due_soon, due_date):
            self._name_as_before(sample, "Nước khoáng Vĩnh An 500 mL")

        self._migrate()

        self.assertEqual(due_soon.customer_sample_name, self.script.XML_SAMPLES["demo_sample_lead_due_soon"][1])
        self.assertEqual(due_date.customer_sample_name, self.script.XML_SAMPLES["demo_sample_due_date"][1])

    def test_upgrade_keeps_a_name_changed_during_a_demo(self):
        sample = reference_as(self.env[MODEL_SAMPLE], "sol_demo.demo_sample_cabbage_draft")
        self._name_as_before(sample, "Bắp cải khách đổi tên")

        self._migrate()

        self.assertEqual(sample.customer_sample_name, "Bắp cải khách đổi tên")

    def test_every_demo_sample_names_its_product_after_the_upgrade(self):
        names = set(self.env[MODEL_SAMPLE].sudo().search([]).mapped("customer_sample_name"))

        self.assertFalse(names & {old for old, _new in self.script.XML_SAMPLES.values()})
        for table in self.script.SEEDED_SAMPLES.values():
            self.assertFalse(names & set(table))
