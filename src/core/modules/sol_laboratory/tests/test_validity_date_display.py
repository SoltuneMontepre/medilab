from lxml import etree

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_REGULATION,
    MODEL_TESTING_METHOD,
)

VALIDITY_FIELDS = ("valid_from", "valid_until")


@tagged("post_install", "-at_install")
class TestValidityDateDisplay(TransactionCase):
    """Odoo's date field leaves out the year of a date in the current year unless it shows the date as numbers, so
    every validity date of a certificate or regulation is shown as numbers, with its year."""

    def validity_nodes(self, model, view_type):
        arch = self.env[model].get_views([(False, view_type)])["views"][view_type]["arch"]
        return etree.fromstring(arch).xpath(" | ".join(f"//field[@name='{name}']" for name in VALIDITY_FIELDS))

    def test_certificate_and_regulation_validity_dates_show_their_year(self):
        for model in (MODEL_ACCREDITATION_CERTIFICATE, MODEL_REGULATION):
            for view_type in ("list", "form"):
                with self.subTest(model=model, view_type=view_type):
                    nodes = self.validity_nodes(model, view_type)
                    self.assertTrue(nodes)
                    for node in nodes:
                        self.assertIn("'numeric': true", node.get("options", ""))

    def test_a_methods_certificates_show_the_year_of_their_validity(self):
        nodes = self.validity_nodes(MODEL_TESTING_METHOD, "form")
        self.assertTrue(nodes)
        for node in nodes:
            self.assertIn("'numeric': true", node.get("options", ""))
