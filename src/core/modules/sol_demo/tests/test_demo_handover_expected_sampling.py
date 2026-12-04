from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE,
    MODEL_SAMPLING_REQUIREMENT,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as


@tagged("post_install", "-at_install")
class TestDemoHandoverExpectedSampling(TransactionCase):
    def sample(self, name):
        return reference_as(self.env[MODEL_SAMPLE], f"sol_demo.{name}")

    def line(self, record, sample):
        lines = reference_as(self.env[MODEL_HANDOVER_RECORD], f"sol_demo.{record}").sample_ids
        return lines.filtered(lambda line: line.sample_id == self.sample(sample))

    def counts(self, line):
        return line.expected_count, line.actual_count, line.extra_count, line.missing_count

    def test_handed_over_samples_expect_what_the_sampling_requirements_of_their_methods_need(self):
        for name, count in (
            ("demo_sample_collecting", 1),
            ("demo_sample_collecting_large", 1),
            ("demo_sample_collected", 1),
            ("demo_sample_bottled_water_paid", 3),
        ):
            sample = self.sample(name)
            rows = sample.expected_sampling_ids
            ways = self.env[MODEL_PARAMETER_METHOD].search([("parameter_id", "in", sample.test_ids.parameter_id.ids)])
            calculated, _missing = self.env[MODEL_SAMPLING_REQUIREMENT]._sampling_rows(
                sample.sample_type_id, rows.method_ids
            )
            with self.subTest(sample=name):
                self.assertEqual(sample.expected_sample_count, count)
                self.assertLessEqual(rows.method_ids, ways.method_id)
                self.assertEqual(
                    {(row.container_type, row.preservation, row.amount) for row in rows},
                    {
                        (row["requirements"][:1].container_type, row["requirements"][:1].preservation, row["amount"])
                        for row in calculated
                    },
                )

    def test_the_record_being_collected_lists_the_expected_samples(self):
        line = self.line("demo_handover_record_collecting", "demo_sample_collecting")

        self.assertEqual(self.counts(line), (1, 1, 0, 0))

    def test_the_signed_record_hands_over_one_extra_sample(self):
        line = self.line("demo_handover_record_signed", "demo_sample_reception_good")

        self.assertEqual(self.counts(line), (1, 2, 1, 0))

    def test_the_record_handed_over_short_misses_samples_for_another_collection(self):
        line = self.line("demo_handover_record_fewer", "demo_sample_bottled_water_paid")

        self.assertEqual(self.counts(line), (3, 1, 0, 2))
