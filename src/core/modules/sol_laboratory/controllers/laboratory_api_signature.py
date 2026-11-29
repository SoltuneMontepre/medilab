import base64

from odoo import http
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.medilab_mobile import INVALID_CODE, SIGNATURE_MAX_BYTES, TOO_MANY_CODES
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime, laboratory_api_route, refusal_answer
from odoo.addons.sol_laboratory.services.mobile_uploads import decoded_base64
from odoo.addons.sol_laboratory.services.signing_confirmation import SigningCodesLocked


class LaboratoryApiSignature(http.Controller):
    """The signature the person keeps and the code that opens the phone's signing window, on Medilab Mobile."""

    @laboratory_api_route("/me/signature", ["GET"], "getMySignature", permission=False)
    def get_signature(self, device, _body):
        return _signature_values(device)

    @laboratory_api_route("/me/signature", ["PUT"], "setMySignature", permission=False)
    def set_signature(self, device, body):
        env = device.env
        image = decoded_base64(
            body["image"],
            SIGNATURE_MAX_BYTES,
            env._("A signature image is at most 1 MiB."),
            env._("The signature is not valid base64."),
        )
        _person(device)._signing_set_image(image)
        return _signature_values(device)

    @laboratory_api_route("/signing-confirmation", ["POST"], "confirmSigning", permission=False)
    def confirm_signing(self, device, body):
        # A wrong code is answered, not raised, so the count of wrong codes is kept.
        if error := _person(device)._signing_try_code(body["code"]):
            if isinstance(error, SigningCodesLocked):
                return refusal_answer(TOO_MANY_CODES, error.args[0], error.retry_after)
            return refusal_answer(INVALID_CODE, error.args[0])
        return {"confirmed_until": api_datetime(device.sudo().signing_confirmed_until)}


def _person(device):
    person = device.env[MODEL_PERSON]._current()
    if not person:
        raise UserError(device.env._("Only a person of the laboratory keeps a signature."))
    return person


def _signature_values(device):
    person = _person(device)
    image = person._signing_image()
    return {
        "has_signature": bool(image),
        "has_authenticator": person.has_signing_authenticator,
        "confirmed_until": api_datetime(device.sudo().signing_confirmed_until)
        if person._signing_window_open()
        else None,
        "image": base64.b64encode(bytes(image.raw)).decode() if image else None,
    }
