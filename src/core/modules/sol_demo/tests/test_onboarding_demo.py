from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.sol_onboarding.constants.onboarding import KIND_SCOPE_LINE, KIND_TEST_PARAMETER
from odoo.addons.sol_onboarding.services.adapters.registry import adapter_for
from odoo.addons.sol_onboarding.services.parameter_rules import suggest_parameters
from odoo.addons.sol_onboarding.services.scope_table import read_scope_rows

# The parameters the rules suggest for each row of the backup list, in its order, by English name.
BACKUP_PARAMETERS = [
    ["Samonella spp."],
    ["Microorganisms"],
    ["Escherichia coli"],
    ["Coliforms"],
    ["Staphylococcus aureus"],
    ["Enterobacteriaceae"],
    ["Aerobic plate count"],
    ["Vibrio parahaemolyticus"],
    ["Presumptive Bacillus cereus"],
    ["Yeasts", "Moulds"],
    ["Aerobic plate count"],
    ["Escherichia coli"],
    ["Coliforms"],
    ["Yeasts", "Molds"],
    ["Vibrio parahaemolyticus"],
    ["Listeria monocytogenes"],
    ["Clostridium perfringens"],
    ["Coliforms"],
    ["Escherichia coli"],
    ["Salmonella spp."],
    ["Spores of Sulfite - reducing anaerobes (Clostridia)"],
    ["Pseudomonas aeruginosa"],
    ["Intestinal enterococci"],
    ["Moisture"],
    ["NaCl"],
    ["Nitrite"],
]


@tagged("post_install", "-at_install")
class TestOnboardingDemo(TransactionCase):
    def test_the_demo_keeps_the_shipped_sources_on_and_its_own_source_off(self):
        self.assertTrue(self.env.ref("sol_onboarding.onboarding_source_boa").enabled)
        self.assertTrue(self.env.ref("sol_onboarding.onboarding_source_fda_bam").enabled)
        self.assertFalse(self.env.ref("sol_demo.demo_onboarding_source_boa").enabled)

    def test_the_backup_list_reads_as_the_demo_laboratorys_scope(self):
        with file_open("sol_demo/static/demo/vilas_605_scope.pdf", "rb") as backup:
            rows = read_scope_rows(backup.read())

        self.assertGreaterEqual(len(rows), 20)

    def test_the_rules_name_the_analytes_of_the_backup_list_without_their_technique(self):
        with file_open("sol_demo/static/demo/vilas_605_scope.pdf", "rb") as backup:
            body = backup.read()

        rows = read_scope_rows(body)
        names = [[name.name_en for name in suggest_parameters(row.test_vi, row.test_en, row.limit)] for row in rows]
        self.assertEqual(names, BACKUP_PARAMETERS)
        staged = adapter_for(self.env.ref("sol_onboarding.onboarding_source_boa")).uploaded_scope(body)
        # Rows that name the same analyte by other techniques share one parameter.
        parameters = [record.key for record in staged if record.kind == KIND_TEST_PARAMETER]
        self.assertEqual(len(parameters), len({name.lower() for row in BACKUP_PARAMETERS for name in row}))
        coliform_lines = [
            record
            for record in staged
            if record.kind == KIND_SCOPE_LINE and ("test_parameter", "coliforms") in record.links
        ]
        self.assertGreater(len({line.values["test_name"] for line in coliform_lines}), 1)
