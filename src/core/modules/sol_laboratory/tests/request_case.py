from odoo.fields import Command

from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CUSTOMER,
    MODEL_HANDOVER_RECORD,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.settings import SAFETY_MARGIN_PARAMETER
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.signing_ready import make_ready


class RequestCase(MasterDataCase):
    """A customer's test request created without an order, with one bottled water sample tested for lead."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The due dates the cases expect leave two working days before the expected return date, whatever the default.
        cls.env["ir.config_parameter"].set_int(SAFETY_MARGIN_PARAMETER, 2)
        cls.customer = cls.env[MODEL_CUSTOMER].create({"name": "An Phu Beverage Co., Ltd.", "is_company": True})
        cls.sample_type = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Bottled drinking water"})
        cls.applicability = cls.offer(cls.parameter, cls.sample_type)
        cls.request = cls.create_request()
        cls.sample = cls.request.sample_ids

    @classmethod
    def create_request(cls, **test_values):
        """A request for a lead test on one sample, with the values given for the test."""
        return cls.env[MODEL_TEST_REQUEST].create(
            {
                "customer_id": cls.customer.id,
                "committed_date": "2026-10-20",
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": "Lavie bottled water 1 L",
                            "sample_type_id": cls.sample_type.id,
                            "physical_state": "liquid",
                            "test_ids": [Command.create({"parameter_id": cls.parameter.id, **test_values})],
                        }
                    )
                ],
            }
        )

    @classmethod
    def handover_for(cls, sample):
        """A draft handover record of the sample, taken by the administrator, who has the customer sign it. Its request
        is confirmed first, as the customer signs only for the samples of a confirmed request."""
        if sample.request_id.status == "draft":
            sample.request_id.action_confirm()
        staff = make_ready(cls.env.ref(ADMINISTRATOR_PERSON))
        return (
            cls.env[MODEL_HANDOVER_RECORD]
            .create(
                {
                    "request_id": sample.request_id.id,
                    "handed_over_by_name": "Tran Van Khach",
                    "received_by_id": staff.id,
                    "sample_ids": [
                        Command.create(
                            {
                                "sample_id": sample.id,
                                "packaging_type_id": cls.env.ref("sol_laboratory.packaging_type_bottle").id,
                                "condition": "good",
                            }
                        )
                    ],
                }
            )
            .with_user(staff.user_id)
        )

    @classmethod
    def hand_over(cls, samples):
        """Print the received samples' labels and hand each over to the departments that test it, as sample delivery
        staff do."""
        samples._mark_labels_printed()
        for sample in samples:
            for department in sample._test_departments() - sample.handover_ids.department_id:
                cls.env[MODEL_SAMPLE_HANDOVER].create({"sample_id": sample.id, "department_id": department.id})

    def head_of(self, department):
        """A person who manages the department and may edit samples."""
        head = self.env[MODEL_PERSON].create(
            {
                "name": "Le Thi Hoa",
                "login": "hoa.head",
                "department_id": department.id,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(
                                reference_as(
                                    self.env[MODEL_PERMISSION], f"sol_laboratory.permission_sample_{action}_all"
                                )
                            )
                            for action in ("read", "edit")
                        ]
                    )
                ],
            }
        )
        department.manager_id = head.employee_id
        return head
