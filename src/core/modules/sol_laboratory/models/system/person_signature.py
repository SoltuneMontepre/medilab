from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.sol_laboratory.constants.approvals import (
    SIGNING_CODE_ATTEMPTS,
    SIGNING_CODE_LOCK_MINUTES,
    SIGNING_SESSION_KEY,
)
from odoo.addons.sol_laboratory.constants.audit import MASK_SECRET
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ATTACHMENT,
    MODEL_PERSON,
    MODEL_RES_CONFIG_SETTINGS,
)
from odoo.addons.sol_laboratory.services.signing_confirmation import (
    SIGNING_DEVICE,
    SigningCodeRefused,
    SigningCodesLocked,
    SigningConfirmationRequired,
    code_matches,
    signature_png,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_person as PersonSignatureBase
else:
    PersonSignatureBase = object


# Nhân Sự: the signature image a person keeps and the signing authenticator that confirms their signatures.
class PersonSignature(models.Model, PersonSignatureBase):
    _name = MODEL_PERSON
    _inherit = MODEL_PERSON
    # Every signing code moves them; the trail records the codes as signing_code entries instead.
    _audit_exclude = ("signing_code_failures", "signing_codes_refused_until", "signing_confirmed_until")

    if not TYPE_CHECKING:
        # The PNG of the signature the person keeps, which their signatures copy and documents print.
        signature_attachment_id = fields.Many2one(
            MODEL_IR_ATTACHMENT, copy=False, ondelete="set null", groups=fields.NO_ACCESS
        )
        # Base32 secret of the person's signing authenticator; never shown again once set up.
        signing_totp_secret = fields.Char(copy=False, groups=fields.NO_ACCESS, audit_mask=MASK_SECRET)
        # Wrong signing codes in a row.
        signing_code_failures = fields.Integer(copy=False, groups=fields.NO_ACCESS)
        # Until when signing codes are refused after too many wrong ones.
        signing_codes_refused_until = fields.Datetime(copy=False, groups=fields.NO_ACCESS)
        # Until when the person signs without another code where there is neither a browser nor a phone, such as a
        # script.
        signing_confirmed_until = fields.Datetime(copy=False, groups=fields.NO_ACCESS)
        # Whether the person keeps a signature image.
        has_signature = fields.Boolean(string="Signature Kept", compute="_compute_signing_ready")
        # Whether the person set up their signing authenticator.
        has_signing_authenticator = fields.Boolean(string="Signing Authenticator", compute="_compute_signing_ready")

    @api.depends("signature_attachment_id", "signing_totp_secret")
    def _compute_signing_ready(self):
        for person, kept in zip(self, self.sudo()):
            person.has_signature = bool(kept.signature_attachment_id)
            person.has_signing_authenticator = bool(kept.signing_totp_secret)

    def _signing_image(self):
        """The attachment of the person's signature image, with full rights; empty when they keep none."""
        self.ensure_one()
        return self.sudo().signature_attachment_id

    def _signing_check_ready(self):
        """Refuse a signature of a person who keeps no signature image or has no signing authenticator."""
        self.ensure_one()
        if not self.sudo().signature_attachment_id:
            raise UserError(self.env._("Keep your signature on My Signature before signing."))
        if not self.sudo().signing_totp_secret:
            raise UserError(self.env._("Set up your signing authenticator on My Signature before signing."))

    def _signing_window_open(self):
        """Whether a good code lets the person sign now: on the phone of the call, in the browser of the request, or
        otherwise on the person."""
        self.ensure_one()
        until = self._signing_window_until()
        return bool(until and until > fields.Datetime.now())

    def _signing_window_until(self):
        device = SIGNING_DEVICE.get()
        if device:
            return device.sudo().signing_confirmed_until
        if self._signing_in_browser():
            kept = request.session.get(SIGNING_SESSION_KEY) or {}
            if kept.get("uid") == self.env.uid and kept.get("until"):
                return datetime.fromisoformat(kept["until"])
            return None
        return self.sudo().signing_confirmed_until

    def _signing_in_browser(self):
        return bool(request and getattr(request, "session", None) and request.session.uid == self.env.uid)

    def _signing_open_window(self):
        """Let the person sign without another code for the minutes of the settings, where the window is kept."""
        self.ensure_one()
        minutes = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("signing_confirmation_minutes")
        until = fields.Datetime.now() + timedelta(minutes=minutes)
        device = SIGNING_DEVICE.get()
        if device:
            device.sudo().signing_confirmed_until = until
        elif self._signing_in_browser():
            request.session[SIGNING_SESSION_KEY] = {"uid": self.env.uid, "until": until.isoformat()}
        else:
            self.sudo().signing_confirmed_until = until

    def _signing_try_code(self, code):
        """Check a code of the person's own signing authenticator and open their signing window when it is good. A
        wrong code is counted, and too many in a row refuse codes for a while. Returns None when the code is good,
        otherwise the refusal, which the caller answers without raising so the count is kept."""
        self.ensure_one()
        self._signing_check_self()
        person = self.sudo()
        now = fields.Datetime.now()
        if person.signing_codes_refused_until and person.signing_codes_refused_until > now:
            return self._signing_codes_locked(person.signing_codes_refused_until - now)
        if not person.signing_totp_secret:
            raise UserError(self.env._("Set up your signing authenticator on My Signature before signing."))
        if code_matches(person.signing_totp_secret, code):
            person.signing_code_failures = 0
            self._signing_open_window()
            self._audit("signing_code", self.env._("Good signing code"))
            return None
        failures = person.signing_code_failures + 1
        if failures >= SIGNING_CODE_ATTEMPTS:
            lock = timedelta(minutes=SIGNING_CODE_LOCK_MINUTES)
            person.write({"signing_code_failures": 0, "signing_codes_refused_until": now + lock})
            self._audit("signing_code", self.env._("Signing codes refused after too many wrong ones"))
            return self._signing_codes_locked(lock)
        person.signing_code_failures = failures
        self._audit("signing_code", self.env._("Wrong signing code"))
        return SigningCodeRefused(
            self.env._("The code is wrong or expired. Enter the code your authenticator shows now.")
        )

    def _signing_codes_locked(self, left):
        seconds = max(1, int(left.total_seconds()))
        return SigningCodesLocked(
            self.env._("Too many wrong codes. Try again in %s minutes.", max(1, -(-seconds // 60))), seconds
        )

    def _signing_confirm(self, code):
        """Open the person's signing window with a code, raising the refusal of a wrong one."""
        if error := self._signing_try_code(code):
            raise error

    def _signing_check_self(self):
        if self != self._current():
            raise UserError(self.env._("Only the person themselves signs and sets up their signature."))

    def _signing_set_authenticator(self, secret, code):
        """Keep the secret of the person's signing authenticator once a code of it shows the app holds it. Replacing
        one needs an open signing window, given by a code of the old one."""
        self.ensure_one()
        self._signing_check_self()
        if self.sudo().signing_totp_secret and not self._signing_window_open():
            raise UserError(self.env._("Enter a code of your current signing authenticator before replacing it."))
        if not code_matches(secret, code):
            raise UserError(self.env._("The code is wrong or expired. Enter the code your authenticator shows now."))
        self.sudo().write({"signing_totp_secret": secret, "signing_code_failures": 0})
        self._signing_open_window()

    def _signing_set_image(self, data):
        """Keep a drawn or uploaded PNG or JPEG as the person's signature. It needs an open signing window, so whoever
        holds the session cannot set it."""
        self.ensure_one()
        self._signing_check_self()
        if not self.sudo().signing_totp_secret:
            raise UserError(self.env._("Set up your signing authenticator before keeping your signature."))
        if not self._signing_window_open():
            raise SigningConfirmationRequired(
                self.env._("Enter a code of your signing authenticator to change your signature.")
            )
        png = signature_png(data, self.env)
        attachments = self.env[MODEL_IR_ATTACHMENT].sudo()
        old = self.sudo().signature_attachment_id
        image = attachments.create(
            {
                "name": f"signature-{self.id}.png",
                "raw": png,
                "mimetype": "image/png",
                "res_model": MODEL_PERSON,
                "res_id": self.id,
                "res_field": "signature_attachment_id",
            }
        )
        self.sudo().signature_attachment_id = image
        old.unlink()

    def _signing_remove_image(self):
        """Remove the person's signature image; signatures they gave keep their copies."""
        self.ensure_one()
        old = self.sudo().signature_attachment_id
        self.sudo().signature_attachment_id = False
        old.unlink()

    def action_remove_signature(self):
        """An administrator removes a person's signature image, such as one that is not theirs."""
        self._check_permission("edit")
        for person in self:
            person._signing_remove_image()

    def action_reset_signing_authenticator(self):
        """An administrator resets a person's signing authenticator, such as after a lost phone; the person sets up a
        new one before signing again."""
        self._check_permission("edit")
        self.sudo().write(
            {
                "signing_totp_secret": False,
                "signing_code_failures": 0,
                "signing_codes_refused_until": False,
                "signing_confirmed_until": False,
            }
        )
