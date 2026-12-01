from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_REQUEST_PARTY, MODEL_TEST_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestDetailsBase
else:
    TestRequestDetailsBase = object


# Yêu Cầu Thử Nghiệm: the request details Sales confirmed with the customer when sending the quotation.
class TestRequestDetails(models.Model, TestRequestDetailsBase):
    _inherit = MODEL_TEST_REQUEST

    if not TYPE_CHECKING:
        # The party the report names, with its address, tax ID, contact, phone and e-mail; the customer when empty.
        report_party_id = fields.Many2one(
            MODEL_REQUEST_PARTY, string="On the Report", ondelete="restrict", index="btree_not_null"
        )
        # What the customer has the samples tested for.
        purpose = fields.Text(string="Purpose of Testing")
        # True when the customer wants the sample material that is not tested back.
        return_untested = fields.Boolean(string="Return Untested Material")
        # What the customer asks about the return.
        return_note = fields.Text()
        # The address the report is delivered to.
        delivery_address = fields.Text()
        # How many printed copies of the report the customer wants.
        printed_copies = fields.Integer(default=1)
        # What else the customer asks the laboratory to mind.
        customer_note = fields.Text()

    def _report_party_lines(self):
        """The name and the one-line address the report is made out to: the report party's, or the customer's."""
        self.ensure_one()
        party = self.sudo().report_party_id
        if party:
            return party.name or "", party._one_line_address()
        partner = self.sudo().customer_id.partner_id
        address = (line.strip() for line in partner._display_address(without_name=True).splitlines())
        return partner.name or "", ", ".join(filter(None, address))
