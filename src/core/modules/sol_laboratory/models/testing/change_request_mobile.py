from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import AccessError

from odoo.addons.sol_laboratory.constants.approvals import PURPOSE_CHANGE_REQUEST, STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.laboratory_files import PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_CHAIN,
    MODEL_CHANGE_REQUEST,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.services.document_code import document_code
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.mobile_documents import document_screen
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request as ChangeRequestMobileBase
else:
    ChangeRequestMobileBase = object


# Yêu Cầu Thay Đổi: what Medilab Mobile reads and does with change requests, with the person's rights: approving or
# rejecting one through its approval chain.
class ChangeRequestMobile(models.Model, ChangeRequestMobileBase):
    _name = MODEL_CHANGE_REQUEST
    _inherit = MODEL_CHANGE_REQUEST

    @api.model
    def _mobile_waiting(self):
        """The change requests waiting for the person's approval, oldest first.
        Whether they may sign is computed, so the requests are filtered after searching."""
        return self.search([("status", "=", STATE_REQUESTED)], order="create_date, id").filtered("approval_can_sign")

    @api.model
    def _mobile_awaiting(self, offset, limit):
        """A page of the requests waiting for the person, and whether another page follows."""
        waiting = self._mobile_waiting()
        return waiting[offset : offset + limit], len(waiting) > offset + limit

    @api.model
    def _may_sign_awaiting(self):
        """Whether change requests can wait for the person's approval: they may sign change requests and hold the role
        of a level of an active change-request chain."""
        if not self._has_permission("sign"):
            return False
        roles = self.env[MODEL_PERSON]._current().sudo().role_ids
        chains = self.env[MODEL_APPROVAL_CHAIN].sudo().search([("purpose", "=", PURPOSE_CHANGE_REQUEST)])
        return any(level.role_id in roles for level in chains.level_ids)

    def _mobile_values(self):
        """The change requests as Medilab Mobile lists them."""
        statuses = dict(self._fields["status"]._description_selection(self.env))
        return [
            {
                "id": request.id,
                "code": request.code or "",
                "document_name": request.document_name or "",
                "requested_change": request.requested_change or "",
                "requested_by": request.sudo().requested_by_id.name or "",
                "requested_at": api_datetime(request.create_date),
                "status": request.status,
                "status_label": statuses.get(request.status or "", ""),
            }
            for request in self
        ]

    def _mobile_detail(self):
        """The change request with why it is needed, its target document and what the person may do with it."""
        self.ensure_one()
        return {
            **self._mobile_values()[0],
            "reason": self.reason or "",
            "rejection_reason": self.rejection_reason or "",
            "document": self._mobile_target(self.document_model, self.document_id),
            "new_document": self._mobile_target(self.document_model, self.new_document_id),
            "actions": {
                "sign": self.status == STATE_REQUESTED and self.approval_can_sign,
                "reject": self.status == STATE_REQUESTED and self.approval_can_reject,
            },
        }

    def _mobile_target(self, model_name, record_id):
        """The document the change request points to when it exists and the person may read it."""
        if not model_name or not record_id or model_name not in self.env:
            return None
        record = dynamic_model(self.env, model_name).browse(record_id).exists()._filtered_access("read")
        if not record:
            return None
        return {
            "model": model_name,
            "id": record.id,
            "code": document_code(record),
            "screen": document_screen(record),
        }

    def _sign_from_phone(self):
        """Approve the change request through its approval chain."""
        self.ensure_one()
        try:
            self.action_sign()
        except AccessError as error:
            raise LaboratoryFileError(PERMISSION_DENIED, error.args[0]) from error

    def _reject_from_phone(self, reason):
        """Reject the change request with a reason."""
        self.ensure_one()
        try:
            self.action_reject(reason)
        except AccessError as error:
            raise LaboratoryFileError(PERMISSION_DENIED, error.args[0]) from error
