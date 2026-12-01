from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_ORDER_SAMPLE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_order_sample as OrderSampleStatementBase
else:
    OrderSampleStatementBase = object

# The languages a sample's name and amount are stated in for the report.
VIETNAMESE = "vi_VN"
ENGLISH = "en_US"


# Mẫu Của Đơn Hàng: the sample's name and amount as the customer states them, in Vietnamese and in English.
class OrderSampleStatement(models.Model, OrderSampleStatementBase):
    _inherit = MODEL_ORDER_SAMPLE

    if not TYPE_CHECKING:
        # The amount of the sample as the customer states it, such as "2 bottles of 500 mL", in each language.
        customer_amount = fields.Char(string="Customer's Amount", translate=True)
        # The customer's name for the sample in Vietnamese and in English.
        name_vi = fields.Char(string="Name (Vietnamese)", compute="_compute_statement", inverse="_inverse_name_vi")
        name_en = fields.Char(string="Name (English)", compute="_compute_statement", inverse="_inverse_name_en")
        # The customer's amount in Vietnamese and in English.
        amount_vi = fields.Char(string="Amount (Vietnamese)", compute="_compute_statement", inverse="_inverse_amount_vi")
        amount_en = fields.Char(string="Amount (English)", compute="_compute_statement", inverse="_inverse_amount_en")
        # Whether the sample's type is retained after testing and for how many days, from the catalog.
        retention = fields.Char(compute="_compute_retention")

    @api.depends("customer_sample_name", "customer_amount")
    def _compute_statement(self):
        for sample in self:
            vietnamese, english = sample.with_context(lang=VIETNAMESE), sample.with_context(lang=ENGLISH)
            sample.name_vi = vietnamese.customer_sample_name
            sample.name_en = english.customer_sample_name
            sample.amount_vi = vietnamese.customer_amount
            sample.amount_en = english.customer_amount

    @api.depends("sample_type_id.is_retained", "sample_type_id.retention_days")
    def _compute_retention(self):
        for sample in self:
            sample_type = sample.sample_type_id
            if not sample_type.is_retained:
                sample.retention = self.env._("Not retained")
            else:
                sample.retention = self.env._("Retained %(days)s days", days=sample_type.retention_days)

    def _inverse_name_vi(self):
        self._write_name(VIETNAMESE, "name_vi")

    def _inverse_name_en(self):
        self._write_name(ENGLISH, "name_en")

    def _inverse_amount_vi(self):
        self._write_amount(VIETNAMESE, "amount_vi")

    def _inverse_amount_en(self):
        self._write_amount(ENGLISH, "amount_en")

    def _write_name(self, lang, field):
        # A name is required, so an emptied one keeps the name it had in that language.
        for sample in self.filtered(field):
            name = getattr(sample, field)
            if name != sample.with_context(lang=lang).customer_sample_name:
                sample.update_field_translations("customer_sample_name", {lang: name})
                sample.invalidate_recordset(["customer_sample_name"])

    def _write_amount(self, lang, field):
        for sample in self:
            amount = getattr(sample, field) or False
            if amount != (sample.with_context(lang=lang).customer_amount or False):
                sample.with_context(lang=lang).customer_amount = amount
