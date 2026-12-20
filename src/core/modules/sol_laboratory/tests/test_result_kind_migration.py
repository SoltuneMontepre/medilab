from pathlib import Path

from freezegun import freeze_time

from odoo.modules.module import load_script
from odoo.tests import tagged

from .result_case import ResultCase
from .scheduling_case import MONDAY

PRE_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.118.0" / "pre-migrate.py"
LOGGER = "result_kind_migration"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestResultKindMigration(ResultCase):
    """Results as the database held them before result kinds: a number, a free text kept beside its measured value,
    a free text alone, and an empty draft. The lead way quantifies 0.006 mg/g, so a kind suggested again from today's
    catalog would differ."""

    def setUp(self):
        super().setUp()
        self.applicability.write({"lod": 0.002, "loq": 0.006})
        self.number = self.enter(value=0.008)
        self.below_loq_text = self.enter(value=0.004, value_text="<0.006 mg/g (below LOQ)", result_kind=False)
        self.below_loq_text.update_field_translations("value_text", {"vi_VN": "<0,006 mg/g (dưới LOQ)"})
        self.text = self.enter(value=False, value_text="Not detected", result_kind=False)
        self.empty = self.enter(value=False, result_kind=False)
        self.env.flush_all()
        self.env.cr.execute("ALTER TABLE medilab_test_result DROP COLUMN result_kind")
        self.env.invalidate_all()

    def migrate(self):
        load_script(str(PRE_MIGRATE), LOGGER).migrate(self.env.cr, "20.0.1.116.0")
        self.env.invalidate_all()

    def test_a_free_text_becomes_a_description_that_prints_its_text_as_before(self):
        self.migrate()

        self.assertEqual(
            [result.result_kind for result in (self.number, self.below_loq_text, self.text, self.empty)],
            ["measured", "descriptive", "descriptive", False],
        )
        self.assertEqual(self.below_loq_text.value, 0.004)
        self.assertEqual(self.below_loq_text.value_display, "<0.006 mg/g (below LOQ)")
        self.assertEqual(self.below_loq_text.with_context(lang="vi_VN").value_display, "<0,006 mg/g (dưới LOQ)")
        self.assertEqual(self.text.value_display, "Not detected")
        self.assertEqual(self.number.value_display, "0.008")

    def test_running_it_again_changes_nothing(self):
        self.migrate()
        self.number.sudo().write({"result_kind": "below_loq"})
        self.env.flush_all()

        self.migrate()

        self.assertEqual(self.number.result_kind, "below_loq")
