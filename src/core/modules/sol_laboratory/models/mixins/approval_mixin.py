from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.approvals import (
    APPROVAL_SYSTEM_CONTEXT,
    DECISION_REJECTED,
    DECISION_SIGNED,
    PURPOSE_SIGNING,
    STATE_APPROVED,
    STATE_NONE,
    STATE_REJECTED,
    STATE_REQUESTED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_CHAIN,
    MODEL_APPROVAL_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_DOCUMENT_LOCK,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SIGNATURE,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_SIGNING_PROCESS,
)
from odoo.addons.sol_laboratory.services.model_lookup import record_as
from odoo.addons.sol_laboratory.services.signing_confirmation import SigningConfirmationRequired
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_approval_mixin as ApprovalMixinBase
else:
    ApprovalMixinBase = object


# Phê duyệt bằng chữ ký
class ApprovalMixin(models.AbstractModel, ApprovalMixinBase):
    _name = MODEL_APPROVAL_MIXIN
    # Every signed document is audited, and its signatures are entries of its own.
    _inherit = [MODEL_AUDIT_MIXIN]
    _description = "Approval by Signatures"
    # Methods the signing code step may run once the code is good.
    _signing_methods = ("action_sign",)

    if not TYPE_CHECKING:
        # Version of the document that the next signature records; it grows when every signature is withdrawn.
        document_version = fields.Integer(default=1, copy=False)
        # True when the current user may sign the document now.
        approval_can_sign = fields.Boolean(compute="_compute_approval_actions")
        # True when the current user may reject the document now.
        approval_can_reject = fields.Boolean(compute="_compute_approval_actions")
        # True when the current user may withdraw their latest signature or rejection now.
        approval_can_withdraw = fields.Boolean(compute="_compute_approval_actions")

    def write(self, vals):
        content_fields = set(vals) & (self._approval_content_fields() | {"document_version"})
        if content_fields and not self.env.context.get(APPROVAL_SYSTEM_CONTEXT) and self._approval_has_standing():
            raise UserError(self.env._("The document has signatures; withdraw them before changing it."))
        return super().write(vals)

    @api.depends_context("uid")
    def _compute_approval_actions(self):
        for document in self:
            document.approval_can_sign = document._approval_allows(document._approval_check_actor)
            document.approval_can_reject = document._approval_allows(lambda: document._approval_check_actor(True))
            document.approval_can_withdraw = document._approval_allows(document._approval_check_withdraw)

    def action_sign(self):
        self.ensure_one()
        # Signing may issue the document; a second click is refused while the first signature is recorded.
        with self.env[MODEL_DOCUMENT_LOCK]._operation(self):
            self._approval_sign()

    def action_request_sign(self):
        """The Sign button: signs at once while the person's signing window is open, otherwise asks for a code of
        their signing authenticator first."""
        return self._signing_request("action_sign")

    def _signing_request(self, method):
        """Run a method that signs, such as action_sign, or first ask for a signing code when the window is closed.
        What refuses the signature anyway is refused before the code is asked."""
        self.ensure_one()
        if method not in self._signing_methods:
            raise UserError(self.env._("This action does not sign."))
        if method == "action_sign":
            self._approval_check_actor()
        person = self.env[MODEL_PERSON]._current()
        person._signing_check_ready()
        if person._signing_window_open():
            return getattr(self, method)()
        return self.env[MODEL_SIGNING_CONFIRMATION]._open(self, method)

    def _approval_check_signing(self):
        """Refuse a signature of a person without a signature image, a signing authenticator or an open signing
        window."""
        person = self.env[MODEL_PERSON]._current()
        person._signing_check_ready()
        if not person._signing_window_open():
            raise SigningConfirmationRequired(self.env._("Enter a code of your signing authenticator to sign."))

    def _approval_sign(self):
        level = self._approval_check_actor()
        self._approval_check_signing()
        self._approval_record(level, DECISION_SIGNED)
        self._audit("sign", level.name)
        is_last = not self._approval_levels().filtered(lambda other: other.sequence > level.sequence)
        if is_last:
            self._audit("approve", level.chain_id.name)
        self.sudo()._approval_set_state(STATE_APPROVED if is_last else STATE_REQUESTED)

    def action_reject(self, reason):
        self.ensure_one()
        level = self._approval_check_actor(rejecting=True)
        if not ((reason or "").strip()):
            raise UserError(self.env._("A rejection needs a reason."))
        self._approval_record(level, DECISION_REJECTED, reason)
        self._audit("reject", f"{level.name}: {reason}")
        self.sudo()._approval_set_state(STATE_REJECTED)
        self._approval_notify_rejected(reason)

    def action_withdraw(self):
        self.ensure_one()
        row = self._approval_own_row()
        row._withdraw(process_completed=self._approval_process_completed())
        self._audit("withdraw", row.level_name)
        document = self.sudo()
        if document._approval_has_standing():
            document._approval_set_state(STATE_REQUESTED)
            return
        document._approval_restart()

    def _approval_restart(self):
        """Withdraw every signature and rejection that still stands and reopen the document, so it is signed again
        from the first level; the rows stay on record."""
        for document in self.sudo():
            document._approval_open_rows()._record_withdrawal()
            document.with_context(**{APPROVAL_SYSTEM_CONTEXT: True}).write(
                {"document_version": document.document_version + 1}
            )
            document._approval_set_state(STATE_NONE)
            document._approval_reopened()

    def _approval_chain(self, purpose=PURPOSE_SIGNING):
        return (
            self.env[MODEL_APPROVAL_CHAIN]
            .sudo()
            .search([("document_model", "=", self._name), ("purpose", "=", purpose)], limit=1)
        )

    def _approval_process(self):
        # The signing process of the document's current version; empty until its first signature or rejection.
        self.ensure_one()
        return (
            self.env[MODEL_SIGNING_PROCESS]
            .sudo()
            .search(
                [
                    ("document_model", "=", self._name),
                    ("document_id", "=", self.id),
                    ("document_version", "=", self.document_version),
                ],
                limit=1,
            )
        )

    def _approval_levels(self):
        """The levels the document is signed at, in order: those its chain had when its signing process started, or
        the chain's current ones until it starts."""
        process = self._approval_process()
        return process._levels() if process else self._approval_chain().level_ids.sorted("sequence")

    def _approval_start(self):
        # The first signature or rejection of a version fixes the levels it is signed at.
        if not self._approval_process():
            self.env[MODEL_SIGNING_PROCESS].sudo().create(
                {
                    "document_model": self._name,
                    "document_id": self.id,
                    "document_version": self.document_version,
                    "level_ids": [Command.set(self._approval_chain().level_ids.ids)],
                }
            )

    def _approval_requester(self):
        return self.env[MODEL_PERSON].browse()

    def _approval_department(self):
        return self.env[MODEL_DEPARTMENT].browse()

    def _approval_content_fields(self):
        return frozenset()

    def _approval_signs_again(self, level):
        # True when the current user, who already signed the document, may also sign it at the level.
        return False

    def _approval_document_hash(self):
        """The SHA-256 of the content a signature binds to, which the signature records; empty for a document type
        whose content has none."""
        return False

    def _approval_process_completed(self):
        return False

    def _change_request_open(self):
        """True when a change request can be raised on the document now. Types that take change requests override it,
        and _new_version(change_request), which creates the version an approved request asks for."""
        return False

    def _change_request_action(self):
        """The permission action that lets a person raise a change request on the document: editing it, unless the type
        has no edit permission."""
        return "edit"

    def _change_request_ready(self, change_request):
        """True when the approved change request can create its new version now; a type whose new version waits for
        other documents, such as corrected results, says so here and applies the request once they are ready."""
        return True

    def _approval_set_state(self, state):
        # Hosts keep their own status and store the approval state in it.
        pass

    def _approval_reopened(self):
        # Called when the last standing signature is withdrawn; hosts reopen their document here.
        pass

    def _approval_notify_rejected(self, reason):
        message_post = getattr(self, "message_post", None)
        if callable(message_post):
            message_post(body=self.env._("The document was rejected: %s", reason))

    def _approval_open_rows(self):
        # Signatures and rejections of the document that are not withdrawn.
        self.ensure_one()
        return (
            self.env[MODEL_SIGNATURE]
            .sudo()
            .search(
                [
                    ("document_model", "=", self._name),
                    ("document_id", "=", self.id),
                    ("withdrawn_at", "=", False),
                ]
            )
        )

    def _approval_signatures(self):
        """The signatures and rejections of each document, withdrawn ones included, by document id. A form lists them only
        to people who read signatures."""
        signatures = (
            self.env[MODEL_SIGNATURE]
            .sudo()
            .search([("document_model", "=", self._name), ("document_id", "in", self.filtered("id").ids)])
        )
        return {document_id: rows.with_env(self.env) for document_id, rows in signatures.grouped("document_id").items()}

    def _approval_rejection_reason(self):
        """The reason of the document's rejection that stands; empty when it is not rejected."""
        rows = self._approval_open_rows().filtered(lambda row: row.decision == DECISION_REJECTED)
        return rows.sorted("id")[-1:].reason or ""

    def _approval_has_standing(self):
        return bool(
            self.env[MODEL_SIGNATURE]
            .sudo()
            .search_count(
                [
                    ("document_model", "=", self._name),
                    ("document_id", "in", self.ids),
                    ("decision", "=", DECISION_SIGNED),
                    ("withdrawn_at", "=", False),
                ],
                limit=1,
            )
        )

    def _approval_allows(self, check):
        if not self.id:
            return False
        try:
            check()
        except (UserError, AccessError):
            return False
        return True

    def _approval_check_actor(self, rejecting=False):
        # The level the current user signs or rejects at now; refuses when they cannot.
        self.ensure_one()
        if not self._approval_process() and not self._approval_chain():
            raise UserError(self.env._("This document type has no approval chain."))
        rows = self._approval_open_rows()
        if rows.filtered(lambda row: row.decision == DECISION_REJECTED):
            raise UserError(self.env._("The document was rejected; withdraw the rejection first."))
        level = self._approval_next_level(rows)
        if not level:
            raise UserError(self.env._("Every level has already signed."))
        person = self.env[MODEL_PERSON]._current()
        if not self._approval_signer_role(level, person):
            raise UserError(
                self.env._(
                    "Only people with the role %s, or the role of a later level, can act at this level.",
                    level.role_id.name,
                )
            )
        record_as(self, self.env[MODEL_PERMISSION_MIXIN])._check_permission("sign")
        department = self._approval_department()
        if level.same_department and not self._approval_department_matches(department, person):
            raise UserError(self.env._("Only people of the department that did the work can act at this level."))
        if person in rows.signer_id and not self._approval_signs_again(level):
            raise UserError(self.env._("You have already signed this document."))
        if rejecting and not level.can_reject:
            raise UserError(self.env._("This level cannot reject."))
        return level

    def _approval_department_matches(self, department, person):
        return bool(department and person.department_id == department)

    def _approval_next_level(self, rows):
        # The first level of the document that has not signed yet.
        return self._approval_levels().filtered(lambda other: other not in rows.level_id)[:1]

    def _approval_signer_role(self, level, person):
        """The role the person acts with at the level: its own, or else the role of the nearest later level of the
        document they hold, as a higher level signs a lower one in their own name. Empty when they hold neither."""
        later = self._approval_levels().filtered(lambda other: other.sequence > level.sequence)
        roles = person.sudo().role_ids
        return (level | later).filtered(lambda other: other.role_id in roles)[:1].role_id

    def _approval_own_row(self):
        # The latest signature or rejection of the current user that is not withdrawn.
        self.ensure_one()
        person = self.env[MODEL_PERSON]._current()
        row = (
            self._approval_open_rows().filtered(lambda other: other.signer_id == person).sorted("id", reverse=True)[:1]
        )
        if not row:
            raise UserError(self.env._("You have no signature on this document to withdraw."))
        return row

    def _approval_check_withdraw(self):
        self._approval_own_row()._check_withdrawable(self._approval_process_completed())

    def _approval_record(self, level, decision, reason=False):
        person = self.env[MODEL_PERSON]._current()
        role = self._approval_signer_role(level, person)
        self._approval_start()
        signatures = self.env[MODEL_SIGNATURE].sudo()
        image = signatures._image_copy(person) if decision == DECISION_SIGNED else signatures.signature_attachment_id
        signatures.create(
            {
                "document_model": self._name,
                "document_id": self.id,
                "document_version": self.document_version,
                "document_hash": self._approval_document_hash(),
                "level_id": level.id,
                "signer_id": person.id,
                "signer_name": person.name,
                "signer_role": in_every_language(self.env, lambda lang: role.with_context(lang=lang).name),
                "level_name": in_every_language(self.env, lambda lang: level.with_context(lang=lang).name),
                "decision": decision,
                "reason": reason,
                "signature_attachment_id": image.id,
            }
        )
