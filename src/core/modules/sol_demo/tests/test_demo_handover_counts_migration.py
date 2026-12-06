from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_EXPECTED_SAMPLING, MODEL_HANDOVER_RECORD, MODEL_SAMPLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.61.0"
EARLIER_VERSION = "20.0.1.60.0"


@tagged("post_install", "-at_install")
class TestDemoHandoverCountsMigration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pre = load_script(str(MIGRATIONS / "pre-migrate.py"), "demo_handover_counts_pre")
        cls.post = load_script(str(MIGRATIONS / "post-migrate.py"), "demo_handover_counts_post")

    def sample(self, name):
        return reference_as(self.env[MODEL_SAMPLE], f"sol_demo.{name}")

    def line(self, record, sample):
        lines = reference_as(self.env[MODEL_HANDOVER_RECORD], f"sol_demo.{record}").sample_ids
        return lines.filtered(lambda line: line.sample_id == self.sample(sample))

    def counts(self, line):
        return line.expected_count, line.actual_count, line.extra_count, line.missing_count

    def as_before(self, line, expected, actual, extra=0, missing=0):
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE medilab_handover_record_sample "
            "SET expected_count = %s, actual_count = %s, extra_count = %s, missing_count = %s WHERE id = %s",
            (expected, actual, extra, missing, line.id),
        )
        self.env.invalidate_all()

    def upgrade(self, load_data=None):
        """Run the upgrade: pre-migrate, the data files, which ``load_data`` stands for, and post-migrate."""
        self.pre.migrate(self.env.cr, EARLIER_VERSION)
        if load_data:
            load_data()
            self.env.flush_all()
        self.post.migrate(self.env.cr, EARLIER_VERSION)
        self.env.invalidate_all()

    def expected_sampling_of(self, sample):
        """The demo sample's expected sampling, removed as before the upgrade and restored by the data files."""
        rows = self.sample(sample).expected_sampling_ids
        values = rows.copy_data()
        rows.unlink()
        return lambda: self.env[MODEL_EXPECTED_SAMPLING].create(values)

    def test_a_draft_line_counts_the_new_expected_samples_and_keeps_the_actual_ones_entered(self):
        line = self.line("demo_handover_record_collecting", "demo_sample_collecting")
        load_data = self.expected_sampling_of("demo_sample_collecting")
        self.as_before(line, 0, 2)

        self.upgrade(load_data)

        self.assertEqual(self.counts(line), (1, 2, 1, 0))

    def test_a_draft_line_left_at_its_expected_samples_follows_them(self):
        line = self.line("demo_handover_record_collecting", "demo_sample_collecting")
        self.as_before(line, 2, 2)

        self.upgrade()

        self.assertEqual(self.counts(line), (1, 1, 0, 0))

    def test_a_signed_line_keeps_what_the_customer_signed(self):
        line = self.line("demo_handover_record_signed", "demo_sample_reception_good")
        self.assertEqual(line.record_id.status, "signed")
        self.as_before(line, 2, 3, extra=1)

        self.upgrade(
            lambda: self.env[MODEL_EXPECTED_SAMPLING].create(
                {"sample_id": line.sample_id.id, "group_number": 2, "container_type": "Sterile glass bottle"}
            )
        )

        self.assertEqual(self.counts(line), (2, 3, 1, 0))

    def test_upgrading_twice_changes_nothing_more(self):
        line = self.line("demo_handover_record_collecting", "demo_sample_collecting")
        self.as_before(line, 0, 2)
        self.upgrade()

        self.upgrade()

        self.assertEqual(self.counts(line), (1, 2, 1, 0))
