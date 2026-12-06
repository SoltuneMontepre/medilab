from datetime import date

from odoo.fields import Command

from odoo.addons.sol_commerce.constants.models import MODEL_PARAMETER_PRICE, MODEL_SERVICE_PACKAGE, MODEL_TAX
from odoo.addons.sol_laboratory.constants.models import MODEL_REGULATION, MODEL_REGULATION_LIMIT, MODEL_SAMPLE_TYPE
from odoo.addons.sol_laboratory.tests.common import MasterDataCase


class PricingCase(MasterDataCase):
    """VAT 10% with a reduced 8% period in the first half of 2025, the lead parameter priced with it, and a sample type
    the regulations of the case's packages limit their parameters on."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vat = cls.env[MODEL_TAX].create(
            {
                "code": "TEST-VAT10",
                "name": "VAT 10%",
                "rate_ids": [
                    Command.create({"rate": 8, "valid_from": date(2025, 1, 1), "valid_until": date(2025, 6, 30)}),
                    Command.create({"rate": 10, "valid_from": date(2025, 7, 1)}),
                ],
            }
        )
        cls.lead_price = cls.create_price(cls.parameter, 150000)
        cls.regulated_type = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Regulated water", "code": "LM-REGULATED"})

    @classmethod
    def create_price(cls, parameter, price, tax=None):
        """A price of the parameter that has applied since 2020."""
        return cls.env[MODEL_PARAMETER_PRICE].create(
            {
                "parameter_id": parameter.id,
                "tax_id": (tax or cls.vat).id,
                "period_ids": [Command.create({"list_price": price, "valid_from": date(2020, 1, 1)})],
            }
        )

    @classmethod
    def regulate(cls, parameters, sample_type, regulation=None, code="QCVN TEST"):
        """Make the regulation, or a new one applying to the sample type, limit the parameters on it, offering there
        each parameter that has no way of testing on it yet."""
        regulation = regulation or cls.env[MODEL_REGULATION].create(
            {"code": code, "name": "Test regulation", "sample_type_ids": sample_type.ids}
        )
        limited = regulation.limit_ids.filtered(lambda limit: limit.sample_type_id == sample_type).parameter_id
        for parameter in parameters - limited:
            if sample_type not in parameter.sample_type_ids:
                cls.offer(parameter, sample_type)
            cls.env[MODEL_REGULATION_LIMIT].create(
                {
                    "regulation_id": regulation.id,
                    "parameter_id": parameter.id,
                    "sample_type_id": sample_type.id,
                    "limit_text": "Not detected",
                }
            )
        return regulation

    @classmethod
    def create_package(cls, *lines, code="PKG-1", sample_type=None, regulation=None):
        """A package of the parameters that follows the regulation, or a new one limiting them on the sample type, by
        default the case's regulated type."""
        parameters = cls.parameter.browse(list(dict.fromkeys(parameter.id for parameter, _quantity in lines)))
        regulation = regulation or cls.regulate(parameters, sample_type or cls.regulated_type, code=f"QCVN {code}")
        return cls.env[MODEL_SERVICE_PACKAGE].create(
            {
                "code": code,
                "name": "Heavy metals basic",
                "regulation_id": regulation.id,
                "tax_id": cls.vat.id,
                "line_ids": [
                    Command.create({"parameter_id": parameter.id, "quantity": quantity})
                    for parameter, quantity in lines
                ],
            }
        )
