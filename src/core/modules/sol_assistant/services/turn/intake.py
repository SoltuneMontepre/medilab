"""The person's message as the turn takes it in: checked, then kept with its images before anything is sent."""

from odoo import fields
from odoo.tools.mimetypes import guess_mimetype

from odoo.addons.sol_assistant.constants.assistant import (
    IMAGE_BYTES,
    IMAGE_FORMATS,
    IMAGES_PER_MESSAGE,
    MESSAGE_LENGTH,
    ROLE_PERSON,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ATTACHMENT


class TurnRefused(Exception):
    """A message the turn does not send, such as one past a daily limit; the message is in the person's language."""


def checked_text(env, text):
    """The message's text, refused when it is too long."""
    text = (text or "").strip()
    if len(text) > MESSAGE_LENGTH:
        raise TurnRefused(env._("A message holds at most %s characters.", MESSAGE_LENGTH))
    return text


def checked_images(env, images):
    """The message's images as (file name, content, type), refused when there are too many, of another type or too
    large. The type is read from the content, not from the name."""
    if len(images) > IMAGES_PER_MESSAGE:
        raise TurnRefused(env._("A message holds at most %s images.", IMAGES_PER_MESSAGE))
    checked = []
    for name, raw in images:
        mimetype = guess_mimetype(raw)
        if mimetype not in IMAGE_FORMATS:
            raise TurnRefused(env._("%s is not a PNG, JPEG, GIF or WebP image.", name))
        if len(raw) > IMAGE_BYTES:
            raise TurnRefused(env._("%(name)s is larger than %(size)s MB.", name=name, size=IMAGE_BYTES / 1_000_000))
        checked.append((name, raw, mimetype))
    return checked


def keep_message(messages, conversation, text, images):
    """Keep the person's message and its images in the conversation, which it names while it has no title of its
    own."""
    env = messages.env
    conversation._title_from(text or env._("Image"))
    conversation.last_used_at = fields.Datetime.now()
    message = messages.create({"conversation_id": conversation.id, "role": ROLE_PERSON, "text": text})
    if images:
        # sudo: the images are attached to the message, which only the turn writes.
        message.image_ids = (
            env[MODEL_IR_ATTACHMENT]
            .sudo()
            .create(
                [
                    {"name": name, "raw": raw, "mimetype": mimetype, "res_model": message._name, "res_id": message.id}
                    for name, raw, mimetype in images
                ]
            )
        )
    return message
