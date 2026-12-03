from odoo.tests import tagged

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import MODEL_REQUEST_PARTY, MODEL_TEST_REQUEST


@tagged("post_install", "-at_install")
class TestReportParty(ReportCase):
    """The report of the completed lead request names the party Sales confirmed, or else the customer."""

    def setUp(self):
        super().setUp()
        self.complete()

    def test_the_report_names_the_party_on_the_report(self):
        self.request.report_party_id = self.env[MODEL_REQUEST_PARTY].create(
            {"name": "Công ty TNHH Thực phẩm Sao Mai", "address": "45 Lê Lợi\nQuận 1, TP. Hồ Chí Minh"}
        )

        header = self.report()._print_header()

        self.assertEqual(header["customer"], "Công ty TNHH Thực phẩm Sao Mai")
        self.assertEqual(header["address"], "45 Lê Lợi, Quận 1, TP. Hồ Chí Minh")

    def test_without_a_party_the_report_names_the_customer(self):
        header = self.report()._print_header()

        self.assertEqual(header["customer"], self.customer.partner_id.name)

    def test_a_request_from_an_order_keeps_the_details_sales_confirmed(self):
        party = self.env[MODEL_REQUEST_PARTY].create({"name": "Công ty Sao Mai", "address": "45 Lê Lợi"})
        request = self.env[MODEL_TEST_REQUEST].create_from_order(
            self.customer,
            [
                {
                    "customer_sample_name": "Nước khoáng La Vie 500 mL, lô 2411",
                    "sample_type_id": self.sample.sample_type_id.id,
                    "physical_state": "liquid",
                    "lines": [{"parameter_id": self.parameter.id}],
                }
            ],
            report_language="en",
            delivery_method="post",
            details={
                "report_party_id": party.id,
                "purpose": "Product declaration",
                "return_untested": True,
                "return_note": "At report pickup",
                "delivery_address": "45 Lê Lợi",
                "printed_copies": 2,
                "customer_note": "Keep the bottles upright",
            },
        )

        self.assertEqual(request.report_party_id, party)
        self.assertEqual(request.purpose, "Product declaration")
        self.assertTrue(request.return_untested)
        self.assertEqual(request.return_note, "At report pickup")
        self.assertEqual(request.delivery_method, "post")
        self.assertEqual(request.delivery_address, "45 Lê Lợi")
        self.assertEqual(request.printed_copies, 2)
        self.assertEqual(request.customer_note, "Keep the bottles upright")
        self.assertEqual(request._report_party_lines(), ("Công ty Sao Mai", "45 Lê Lợi"))
