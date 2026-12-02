from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_HANDOVER_RECORD,
    MODEL_PERSON,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_person as PersonBase
else:
    PersonBase = object


# Nhân Sự: how many documents wait for the person in each app of Medilab Mobile.
class PersonMobileWaiting(models.Model, PersonBase):
    _inherit = MODEL_PERSON

    @api.model
    def _mobile_waiting(self):
        """How many documents wait for the current person in each app, as many as the app lists: results, test reports
        and change requests waiting for their signature, and draft handover records waiting for the customer's
        signature on their phone. An app the person may not use counts none; a module adds the counts of its own
        apps."""
        can = self._mobile_can()
        counted = (
            ("results", "sign_results", self.env[MODEL_TEST_RESULT]),
            ("test_reports", "sign_reports", self.env[MODEL_TEST_REPORT]),
            ("change_requests", "sign_change_requests", self.env[MODEL_CHANGE_REQUEST]),
            ("handover_records", "read_handover_records", self.env[MODEL_HANDOVER_RECORD]),
        )
        return {name: len(model._mobile_waiting()) if can[flag] else 0 for name, flag, model in counted}
