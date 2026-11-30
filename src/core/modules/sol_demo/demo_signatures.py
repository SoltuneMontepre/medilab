import io
import os
import unicodedata
from datetime import timedelta

from PIL import Image, ImageDraw, ImageFont

from odoo import fields
from odoo.tools.misc import file_path

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ATTACHMENT, MODEL_PERSON

DEMO_SIGNING_SECRET_VARIABLE = "MEDILAB_DEMO_SIGNING_SECRET"
# The secret of every demo person's signing authenticator, in base32, which an authenticator app adds as a key.
DEFAULT_DEMO_SIGNING_SECRET = "MEDILABDEMOSIGNINGKEY234567ABCDE"
# A handwriting font bundled with Odoo.
SIGNATURE_FONT = "web/static/fonts/sign/LaBelleAurore-Regular.ttf"
INK = (22, 43, 120, 255)


def demo_signing_secret():
    return os.environ.get(DEMO_SIGNING_SECRET_VARIABLE) or DEFAULT_DEMO_SIGNING_SECRET


def signature_image(name):
    """A PNG of the name written by hand and underlined, on a transparent background."""
    # The handwriting font has no Vietnamese letters, as many signatures do not.
    text = unicodedata.normalize("NFKD", name.replace("Đ", "D").replace("đ", "d"))
    text = "".join(letter for letter in text if not unicodedata.combining(letter))
    font = ImageFont.truetype(file_path(SIGNATURE_FONT), 64)
    left, top, right, bottom = font.getbbox(text)
    width, height = right - left + 40, bottom - top + 50
    image = Image.new("RGBA", (int(width), int(height)), (255, 255, 255, 0))
    drawing = ImageDraw.Draw(image)
    drawing.text((20 - left, 15 - top), text, font=font, fill=INK)
    baseline = height - 18
    drawing.line([(16, baseline), (width * 0.55, baseline - 6), (width - 16, baseline - 2)], fill=INK, width=3)
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def demo_people(env):
    """The people of the demo users; the laboratory's own staff never get the published demo secret."""
    users = env["ir.model.data"].sudo().search([("module", "=", "sol_demo"), ("model", "=", "res.users")])
    return env[MODEL_PERSON].sudo().search([("user_id", "in", users.mapped("res_id"))])


def seed_signatures(env):
    """Every demo person keeps a signature of their name and a signing authenticator of the demo secret, and signs the
    demo data without a code until close_signing_windows. A person who already has either keeps it."""
    people = demo_people(env)
    secret = demo_signing_secret()
    for person in people:
        if not person.signing_totp_secret:
            person.signing_totp_secret = secret
        if not person.signature_attachment_id:
            person.signature_attachment_id = (
                env[MODEL_IR_ATTACHMENT]
                .sudo()
                .create(
                    {
                        "name": f"signature-{person.id}.png",
                        "raw": signature_image(person.name),
                        "mimetype": "image/png",
                        "res_model": MODEL_PERSON,
                        "res_id": person.id,
                        "res_field": "signature_attachment_id",
                    }
                )
            )
    people.signing_confirmed_until = fields.Datetime.now() + timedelta(hours=1)


def close_signing_windows(env):
    """The demo people sign again only with a code."""
    demo_people(env).signing_confirmed_until = False
