"""Confirming signatures with a signing authenticator: its secret and codes, the phone a call signs from, and the
signature images people keep."""

import base64
import contextlib
import io
import os
import re
from contextvars import ContextVar
from urllib.parse import quote, urlencode

from PIL import Image, ImageOps

from odoo.exceptions import UserError

from odoo.addons.auth_totp.models.totp import ALGORITHM, DIGITS, TIMESTEP, TOTP, TOTP_SECRET_SIZE
from odoo.addons.sol_laboratory.constants.medilab_mobile import SIGNATURE_MAX_BYTES

# The phone of the API call being served; only the API sets it, never a context key a caller could send.
SIGNING_DEVICE = ContextVar("medilab_signing_device", default=None)
CODE = re.compile(r"^\d{6}$")
ISSUER = "MediLab"
# Largest pixel count decoded from an uploaded signature image, checked before decompressing its pixels, and the box a
# larger signature is shrunk into.
MAX_SIGNATURE_PIXELS = 16_000_000
MAX_SIGNATURE_SIZE = (1200, 600)


class SigningConfirmationRequired(UserError):
    """Signing needs a code of the person's signing authenticator first; the API answers confirmation_required."""


class SigningCodeRefused(UserError):
    """A wrong or expired code; the API answers invalid_code."""


class SigningCodesLocked(UserError):
    """Codes are refused for a while after too many wrong ones; the API answers too_many_codes after retry_after
    seconds."""

    def __init__(self, message, retry_after):
        super().__init__(message)
        self.retry_after = retry_after


@contextlib.contextmanager
def signing_from(device):
    """Serve the block as a call of the phone, so signatures use the phone's confirmation window."""
    token = SIGNING_DEVICE.set(device)
    try:
        yield
    finally:
        SIGNING_DEVICE.reset(token)


def new_secret():
    """A new secret of a signing authenticator, in base32."""
    return base64.b32encode(os.urandom(TOTP_SECRET_SIZE // 8)).decode()


def matched_counter(secret, code):
    """The 30-second step the code matches for the secret, or None when it matches none."""
    code = re.sub(r"\s", "", code or "")
    if not secret or not CODE.match(code):
        return None
    return TOTP(base64.b32decode(secret)).match(int(code))


def code_matches(secret, code):
    """True when the code is a current code of the secret."""
    return matched_counter(secret, code) is not None


def authenticator_url(secret, account):
    """The otpauth address an authenticator app reads from the QR code."""
    label = quote(f"{ISSUER}:{account}", safe=":")
    query = urlencode(
        {"secret": secret, "issuer": ISSUER, "algorithm": ALGORITHM.upper(), "digits": DIGITS, "period": TIMESTEP}
    )
    return f"otpauth://totp/{label}?{query}"


def signature_png(data, env):
    """The PNG of a signature image given as PNG or JPEG bytes; refuses anything else and images over the limit, turns
    photographs upright and shrinks large images."""
    if not data:
        raise UserError(env._("Draw or upload your signature first."))
    if len(data) > SIGNATURE_MAX_BYTES:
        raise UserError(env._("A signature image is at most 1 MiB."))
    try:
        image = Image.open(io.BytesIO(data))
        image_format = image.format
        if image_format not in ("PNG", "JPEG"):
            raise UserError(env._("A signature is a PNG or JPEG image."))
        width, height = image.size
        if width <= 0 or height <= 0 or width * height > MAX_SIGNATURE_PIXELS:
            raise UserError(env._("The signature image has too many pixels; use a smaller image."))
        image.load()
        image = ImageOps.exif_transpose(image)
    except Image.DecompressionBombError as error:
        raise UserError(env._("The signature image has too many pixels; use a smaller image.")) from error
    except OSError as error:
        raise UserError(env._("A signature is a PNG or JPEG image.")) from error
    image.thumbnail(MAX_SIGNATURE_SIZE, Image.Resampling.LANCZOS)
    if image.mode not in ("RGBA", "LA", "L", "RGB"):
        image = image.convert("RGBA")
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()
