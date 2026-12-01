"""People ready to sign in tests: a signature image, a signing authenticator of a known secret and an open signing
window, and the codes of that authenticator."""

import base64
import io
import time
from datetime import timedelta

from PIL import Image, ImageDraw

from odoo import fields

from odoo.addons.auth_totp.models.totp import TIMESTEP, hotp
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ATTACHMENT, MODEL_PERSON

# The secret of every test person's signing authenticator, in base32.
SIGNING_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


def signature_png(width=300, height=100, color=(20, 40, 140, 255)):
    """A small drawn signature as PNG bytes."""
    image = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    ImageDraw.Draw(image).line(
        [
            (10, height - 20),
            (width // 4, 20),
            (width // 2, height - 15),
            (3 * width // 4, 25),
            (width - 10, height - 30),
        ],
        fill=color,
        width=5,
    )
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


SIGNATURE_PNG = signature_png()


def signing_code(secret=SIGNING_SECRET, moment=None):
    """The code the authenticator of the secret shows at the moment, now by default."""
    counter = int((moment if moment is not None else time.time()) // TIMESTEP)
    return f"{hotp(base64.b32decode(secret), counter):06d}"


def wrong_code(secret=SIGNING_SECRET):
    """A code the authenticator of the secret does not show around now."""
    good = {signing_code(secret, time.time() + offset) for offset in (-TIMESTEP, 0, TIMESTEP)}
    return next(code for code in ("000000", "111111", "222222", "333333") if code not in good)


def make_ready(person, image=True, authenticator=True, window=True):
    """Give the person what signing needs: a signature image, a signing authenticator and a signing window that stays
    open through the test, where neither a browser nor a phone keeps it."""
    person = person.sudo()
    if authenticator:
        person.signing_totp_secret = SIGNING_SECRET
    if image and not person.signature_attachment_id:
        person.signature_attachment_id = (
            person.env[MODEL_IR_ATTACHMENT]
            .sudo()
            .create(
                {
                    "name": f"signature-{person.id}.png",
                    "raw": SIGNATURE_PNG,
                    "mimetype": "image/png",
                    "res_model": MODEL_PERSON,
                    "res_id": person.id,
                    "res_field": "signature_attachment_id",
                }
            )
        )
    if window:
        person.signing_confirmed_until = fields.Datetime.now() + timedelta(days=1)
    person.flush_recordset()
    return person.sudo(False)


def sign_shown(record, signature):
    """Have the customer sign a handover record after it was shown to them as its PDF."""
    record.action_sign(signature, record._preview_token())
    return record
