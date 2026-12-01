import base64
import io
from typing import TYPE_CHECKING

import qrcode

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_MY_SIGNATURE, MODEL_PERSON
from odoo.addons.sol_laboratory.services.signing_confirmation import authenticator_url, new_secret

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_my_signature as MySignatureBase
else:
    MySignatureBase = object


# Chữ Ký Của Tôi: the page where a person keeps their signature image and sets up their signing authenticator.
class MySignature(models.TransientModel, MySignatureBase):
    _name = MODEL_MY_SIGNATURE
    _description = "My Signature"
    _transient_max_hours = 0.2

    if not TYPE_CHECKING:
        # Whether the person keeps a signature image.
        has_signature = fields.Boolean(compute="_compute_person_state")
        # Whether the person set up their signing authenticator.
        has_signing_authenticator = fields.Boolean(compute="_compute_person_state")
        # Whether the person signs now without another code in this browser.
        window_open = fields.Boolean(compute="_compute_person_state")
        # The signature image the person keeps now.
        current_signature = fields.Binary(compute="_compute_person_state")
        # A signature the person draws or uploads to keep in place of the current one.
        new_signature = fields.Binary(string="New Signature")
        # A code of the person's signing authenticator, which keeping a signature or replacing the authenticator needs.
        code = fields.Char(string="Authenticator Code")
        # The person's sign-in password, which setting up a signing authenticator without a current one needs.
        password = fields.Char(string="Password")
        # Secret of the signing authenticator being set up; kept on the person once a code of it is good.
        authenticator_secret = fields.Char(readonly=True)
        # QR code of the secret being set up, for the authenticator app to read.
        authenticator_qr = fields.Binary(string="QR Code", compute="_compute_authenticator_qr")
        # A code of the authenticator being set up.
        authenticator_code = fields.Char(string="Code of the New Authenticator")
        # Why the last action was refused.
        error = fields.Char(readonly=True)
        # What the last action did.
        message = fields.Char(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        # An earlier page left open by the person is cleared so an unfinished secret never lingers.
        self.sudo().search([("create_uid", "=", self.env.uid)]).unlink()
        return super().create(vals_list)

    def _person(self):
        # With full rights, as the page is the person's own whatever they may read of other people.
        person = self.env[MODEL_PERSON]._current()
        if not person:
            raise UserError(self.env._("Only a person of the laboratory keeps a signature."))
        return person

    def _compute_person_state(self):
        person = self.env[MODEL_PERSON]._current()
        image = person._signing_image() if person else None
        for page in self:
            page.has_signature = bool(image)
            page.has_signing_authenticator = bool(person and person.has_signing_authenticator)
            page.window_open = bool(person and person._signing_window_open())
            page.current_signature = base64.b64encode(bytes(image.raw)).decode() if image else False

    def _compute_authenticator_qr(self):
        for page in self:
            if not page.authenticator_secret:
                page.authenticator_qr = False
                continue
            url = authenticator_url(page.authenticator_secret, self.env.user.login)
            output = io.BytesIO()
            qrcode.make(url, box_size=4).save(output)
            page.authenticator_qr = base64.b64encode(output.getvalue()).decode()

    def _reopen(self, **values):
        self.write(
            {
                "error": False,
                "message": False,
                "code": False,
                "password": False,
                "authenticator_code": False,
                **values,
            }
        )
        self.invalidate_recordset(["has_signature", "has_signing_authenticator", "window_open", "current_signature"])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("My Signature"),
            "res_model": self._name,
            "res_id": self.id,
            "views": [[False, "form"]],
            "target": "new",
        }

    def _confirm(self):
        """Open the person's signing window with the code entered, when it is closed. Returns the refusal's message."""
        person = self._person()
        if person._signing_window_open():
            return None
        if not self.code:
            return self.env._("Enter the code your signing authenticator shows now.")
        error = person._signing_try_code(self.code)
        return error.args[0] if error else None

    def action_start_authenticator(self):
        self.ensure_one()
        return self._reopen(authenticator_secret=new_secret())

    def action_cancel_authenticator(self):
        self.ensure_one()
        return self._reopen(authenticator_secret=False)

    def action_close(self):
        self.unlink()
        return {"type": "ir.actions.act_window_close"}

    def action_save_authenticator(self):
        self.ensure_one()
        person = self._person()
        if person.has_signing_authenticator and (error := self._confirm()):
            return self._reopen(error=error)
        try:
            person._signing_set_authenticator(
                self.authenticator_secret, self.authenticator_code, password=self.password
            )
        except UserError as error:
            return self._reopen(error=error.args[0])
        return self._reopen(authenticator_secret=False, message=self.env._("Your signing authenticator is set up."))

    def action_save_signature(self):
        self.ensure_one()
        person = self._person()
        if not person.has_signing_authenticator:
            return self._reopen(error=self.env._("Set up your signing authenticator before keeping your signature."))
        if not self.new_signature:
            return self._reopen(error=self.env._("Draw or upload your signature first."))
        if error := self._confirm():
            return self._reopen(error=error)
        try:
            person._signing_set_image(bytes(self.new_signature))
        except UserError as error:
            return self._reopen(error=error.args[0])
        return self._reopen(new_signature=False, message=self.env._("Your signature is kept."))
