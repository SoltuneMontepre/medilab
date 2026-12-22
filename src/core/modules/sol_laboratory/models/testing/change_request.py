from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.approvals import (
    PURPOSE_CHANGE_REQUEST,
    STATE_APPLIED,
    STATE_APPROVED,
    STATE_REJECTED,
    STATE_REQUESTED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_MIXIN,
    MODEL_CHANGE_REQUEST,
    MODEL_CODE_MIXIN,
    MODEL_MAIL_MESSAGE,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_CHANGE_REQUEST_APPROVED,
    EVENT_CHANGE_REQUEST_REJECTED,
)
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model, is_versioned_document, model_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request as ChangeRequestBase
else:
    ChangeRequestBase = object

# What the requester asks for; it cannot change once a signature stands.
CONTENT_FIELDS = frozenset({"document_model", "document_id", "requested_change", "reason"})
# The statuses of a request its chain has decided; no signature can be withdrawn then.
DECIDED_STATUSES = (STATE_APPROVED, STATE_REJECTED, STATE_APPLIED)
# The statuses of a request not applied or rejected yet; a document has one such request at a time.
OPEN_STATUSES = (STATE_REQUESTED, STATE_APPROVED)


# Yêu Cầu Thay Đổi
class ChangeRequest(models.Model, ChangeRequestBase):
    _name = MODEL_CHANGE_REQUEST
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_CODE_MIXIN, MODEL_APPROVAL_MIXIN]
    _description = "Change Request"
    _order = "id desc"
    _rec_name = "code"
    _mobile_screen = "change_request"
    # Whoever can edit a document type raises change requests on it; requests are signed, never edited or deleted.
    _permission_actions = ("read", "sign")

    if not TYPE_CHECKING:
        # Unique code from a sequence, such as YCTD.2026.0001.
        code = fields.Char(required=True, readonly=True, copy=False)
        # Technical name of the document to change, such as medilab.test.result.
        document_model = fields.Char(string="Document Type", required=True, readonly=True)
        # Id of the version of the document to change.
        document_id = fields.Many2oneReference(
            model_field="document_model", string="Document Id", required=True, readonly=True
        )
        # The document to change, by its name.
        document_name = fields.Char(string="Document", compute="_compute_document_name")
        # Person who asked for the change; when is the creation time.
        requested_by_id = fields.Many2one(
            MODEL_PERSON, string="Requested By", required=True, readonly=True, ondelete="restrict"
        )
        # What to change.
        requested_change = fields.Text(string="Change", required=True, readonly=True)
        # Why the change is needed.
        reason = fields.Text(required=True, readonly=True)
        # Requested while its chain signs, then approved, rejected or applied.
        status = fields.Selection(
            [
                (STATE_REQUESTED, "Requested"),
                (STATE_APPROVED, "Approved"),
                (STATE_REJECTED, "Rejected"),
                (STATE_APPLIED, "Applied"),
            ],
            required=True,
            default=STATE_REQUESTED,
            readonly=True,
            copy=False,
            index=True,
        )
        # Reason given when the request was rejected.
        rejection_reason = fields.Text(readonly=True, copy=False)
        # Id of the new version created when the change was applied.
        new_document_id = fields.Many2oneReference(
            model_field="document_model", string="New Version", readonly=True, copy=False
        )
        # For a correction of a result printed on an issued report: the change request of that report, which replaces
        # it once the corrected results are approved.
        report_change_request_id = fields.Many2one(
            MODEL_CHANGE_REQUEST, string="Report Change Request", readonly=True, copy=False, ondelete="restrict"
        )
        # For a change request on a report: the result corrections that joined it.
        result_change_request_ids = fields.One2many(
            MODEL_CHANGE_REQUEST, "report_change_request_id", string="Result Corrections"
        )
        # For a correction of a result: the person of the department testing it whom the testing task of the new version
        # is assigned to; empty leaves the task in the department's queue.
        corrector_id = fields.Many2one(MODEL_PERSON, string="Corrector", readonly=True, ondelete="restrict")

    _code_unique = models.Constraint("UNIQUE(code)", "The code of a change request must be unique.")
    _document_idx = models.Index("(document_model, document_id)")

    @api.depends("document_model", "document_id")
    def _compute_document_name(self):
        self.document_name = False
        # One browse per document type, so the names of a page of requests are read together.
        for model, requests in self.grouped("document_model").items():
            if model in self.env:
                documents = self.env[model].sudo().browse(requests.mapped("document_id"))
                for request, document in zip(requests, documents, strict=True):
                    request.document_name = document.display_name

    @api.model
    def _raise(self, document_model, document_id, requested_change, reason, corrector=None):
        """Raise a change request as the current person on a document whose process is completed; only people who can
        edit that type of document can, or deliver reports for a report. A correction of a result is assigned to the
        corrector, by default the tester who held its last testing task."""
        person = self.env[MODEL_PERSON]._current()
        if not person:
            raise UserError(self.env._("Only a person can raise a change request."))
        if not ((requested_change or "").strip()) or not ((reason or "").strip()):
            raise UserError(self.env._("Say what to change and why."))
        if document_model not in self.env or not isinstance(
            self.env[document_model], self.env.registry[MODEL_APPROVAL_MIXIN]
        ):
            raise UserError(self.env._("Change requests are raised on signed documents only."))
        document = self.env[document_model].browse(document_id).exists()
        document._check_permission(document._change_request_action())
        if not document.sudo()._change_request_open():
            raise UserError(self.env._("A change request is raised only on a document whose process is completed."))
        if not document._approval_chain(PURPOSE_CHANGE_REQUEST):
            raise UserError(self.env._("This document type has no change-request chain."))
        if self.sudo().search_count(
            [
                ("document_model", "=", document_model),
                ("document_id", "=", document.id),
                ("status", "in", OPEN_STATUSES),
            ],
            limit=1,
        ):
            raise UserError(self.env._("%s already has an open change request.", document.sudo().display_name))
        report_request = self.env[MODEL_CHANGE_REQUEST]
        corrector_id = False
        if document_model == MODEL_TEST_RESULT:
            corrector_id = document.sudo()._checked_corrector(corrector).id
            report_request = self.env[MODEL_TEST_REPORT]._correction_request(document, requested_change, reason, person)
        request = self.sudo().create(
            {
                "document_model": document_model,
                "document_id": document.id,
                "requested_by_id": person.id,
                "requested_change": requested_change,
                "reason": reason,
                "report_change_request_id": report_request.id,
                "corrector_id": corrector_id,
            }
        )
        if document_model == MODEL_TEST_RESULT:
            # The unissued report that prints the result is not signed until the correction is decided.
            self.env[MODEL_TEST_REPORT]._stop_signing(
                document.sudo().sample_id.request_id, self.env._("A correction of a printed result is requested.")
            )
        return request.with_env(self.env)

    @api.model
    def _raisable_on(self, documents):
        """The documents a change request can be raised on now: their process is completed and no change request on
        them is open, as raising one checks."""
        documents = documents.filtered("id")
        open_ids = set(
            self.sudo()
            .search(
                [
                    ("document_model", "=", documents._name),
                    ("document_id", "in", documents.ids),
                    ("status", "in", OPEN_STATUSES),
                ]
            )
            .mapped("document_id")
        )
        return documents.filtered(
            lambda document: document.id not in open_ids and document.sudo()._change_request_open()
        )

    def action_open_document(self):
        self.ensure_one()
        return self._document()._get_records_action()

    def action_open_new_version(self):
        self.ensure_one()
        return dynamic_model(self.env, self.document_model).browse(self.new_document_id)._get_records_action()

    def action_reject(self, reason):
        rejected = super().action_reject(reason)
        self.sudo().rejection_reason = reason
        return rejected

    def _document(self):
        self.ensure_one()
        model = dynamic_model(self.env, self.document_model)
        if not is_versioned_document(model):
            raise TypeError(f"Model {self.document_model!r} does not support document versions.")
        return model.browse(self.document_id)

    def _apply(self):
        """Create the version of the document the approved request asks for, once the document is ready for it, and
        tell the requester; until then the request stays approved."""
        self.status = STATE_APPROVED
        document = self._document()
        if not document._change_request_open():
            raise UserError(self.env._("%s can no longer be changed; reject the request.", document.display_name))
        if not document._change_request_ready(self):
            return
        version = document._new_version(self)
        self.write({"status": STATE_APPLIED, "new_document_id": version.id})
        self._notify_requester(
            EVENT_CHANGE_REQUEST_APPROVED,
            lambda env: env._(
                "Change request %(code)s was approved: %(document)s has a new version to sign.",
                code=self.code,
                document=document.display_name,
            ),
        )

    def _notify_requester(self, code, body):
        # The requester reads the message in their own language.
        partner = self.sudo().requested_by_id.user_id.partner_id
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            code,
            self,
            f"change_request:{self.id}:{self.status}",
            body,
            subject=self.code,
            partners=partner,
        )

    def _approval_chain(self, purpose=PURPOSE_CHANGE_REQUEST):
        # A change request is signed through the chain its document type has for change requests.
        return model_as(self.env, self.document_model, self.env[MODEL_APPROVAL_MIXIN])._approval_chain(purpose)

    def _approval_department(self):
        return self.sudo()._document()._approval_department()

    def _approval_content_fields(self):
        return CONTENT_FIELDS

    def _approval_process_completed(self):
        # A decision is final: a rejected request stays on record and a new one is raised instead.
        return self.status in DECIDED_STATUSES

    def _approval_set_state(self, state):
        if state == STATE_APPROVED:
            self._apply()
            return
        self.status = STATE_REJECTED if state == STATE_REJECTED else STATE_REQUESTED
        # A rejected correction no longer holds back the report change request it joined.
        waiting = self.report_change_request_id.filtered(lambda request: request.status == STATE_APPROVED)
        if state == STATE_REJECTED and waiting:
            waiting._apply()
        if state == STATE_REJECTED and self.document_model == MODEL_TEST_RESULT:
            # The report the rejected correction held back is signed again.
            result = self.env[MODEL_TEST_RESULT].sudo().browse(self.document_id)
            self.env[MODEL_TEST_REPORT]._follow_corrections(result.sample_id.request_id)

    def _approval_notify_rejected(self, reason):
        self.ensure_one()
        self._notify_requester(
            EVENT_CHANGE_REQUEST_REJECTED,
            lambda env: env._("Change request %(code)s was rejected: %(reason)s", code=self.code, reason=reason),
        )
