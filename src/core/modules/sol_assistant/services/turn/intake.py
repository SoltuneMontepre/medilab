"""The person's message as the turn takes it in: checked, then kept with its images and documents before anything is
sent."""

import mimetypes
from dataclasses import dataclass

from odoo import fields
from odoo.tools.mimetypes import guess_mimetype

from odoo.addons.sol_assistant.constants.assistant import (
    DOCUMENT_EXTENSIONS,
    DOCUMENTS_PER_MESSAGE,
    IMAGE_BYTES,
    IMAGE_FORMATS,
    IMAGES_PER_MESSAGE,
    MESSAGE_LENGTH,
    REFERENCES_PER_MESSAGE,
    ROLE_PERSON,
    UPLOAD_BYTES,
)
from odoo.addons.sol_assistant.services.parts import tagging
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ATTACHMENT, MODEL_IR_CONFIG_PARAMETER


class TurnRefused(Exception):
    """A message the turn does not send, such as an empty one; the message is in the person's language."""


class LimitReached(TurnRefused):
    """A message the turn does not send because the person or the laboratory is past its daily limit, with the limit
    event the person is answered with."""

    def __init__(self, event):
        super().__init__(event["message"])
        self.event = event


@dataclass(frozen=True)
class Phone:
    """The phone a turn was asked from, and the Idempotency-Key its message was sent with."""

    device_id: int
    idempotency_key: str | None = None


class SentAgain(Exception):
    """A message the phone sent again with the Idempotency-Key of one already kept: no second turn runs, and the send
    is answered with the turn of the first."""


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


def checked_documents(env, documents):
    """The message's documents as (file name, content, type), refused when there are too many, of another type or
    larger than the server's upload size. The type is read from the name, as the message box takes them."""
    if len(documents) > DOCUMENTS_PER_MESSAGE:
        raise TurnRefused(env._("A message holds at most %s documents.", DOCUMENTS_PER_MESSAGE))
    # sudo: the upload size is the server's setting, which every person's upload follows.
    limit = env[MODEL_IR_CONFIG_PARAMETER].sudo().get_int("web.max_file_upload_size", UPLOAD_BYTES)
    checked = []
    for name, raw in documents:
        if name.rsplit(".", 1)[-1].lower() not in DOCUMENT_EXTENSIONS:
            raise TurnRefused(env._("%s is not a PDF, Word, Excel, PowerPoint, OpenDocument or CSV document.", name))
        if len(raw) > limit:
            raise TurnRefused(env._("%(name)s is larger than %(size)s MB.", name=name, size=limit // 1_000_000))
        checked.append((name, raw, mimetypes.guess_type(name)[0] or guess_mimetype(raw)))
    return checked


def offered(env, model, record_id):
    """Whether a record the open question offers is one the person may read."""
    documents = model in env and not (env[model]._abstract or env[model]._transient)
    return documents and bool(env[model].search([("id", "=", record_id)], limit=1))


def checked_references(env, references, asked=None):
    """The records the message names, as model and id: each a record of a type the person tags and may read, as
    the tagging reads it, or one the open question `asked` offers; another is left out."""
    if not isinstance(references, list) or len(references) > REFERENCES_PER_MESSAGE:
        raise TurnRefused(env._("A message names at most %s records.", REFERENCES_PER_MESSAGE))
    choices = {(record["model"], record["suggested_id"]) for record in (asked or {}).get("records") or ()}
    kept = []
    for reference in references:
        model, record_id = (
            (reference.get("model"), reference.get("id")) if isinstance(reference, dict) else (None, None)
        )
        if not isinstance(model, str) or not isinstance(record_id, int) or {"model": model, "id": record_id} in kept:
            continue
        if tagging.reference(env, model, record_id) or (
            (model, record_id) in choices and offered(env, model, record_id)
        ):
            kept.append({"model": model, "id": record_id})
    return kept


def named_records(env, references):
    """The records of a stored message's references that the person may still read."""
    records = []
    for reference in references or ():
        if reference["model"] in env:
            records += env[reference["model"]].browse(reference["id"]).exists()._filtered_access("read")
    return records


def named_ids(env, messages):
    """The ids of the records the person's stored messages name, which count as records the conversation has read."""
    return {record.id for message in messages for record in named_records(env, message.references)}


def attached(message, files):
    """The files, as (file name, content, type), stored as attachments of the message."""
    # sudo: the files are attached to the message, which only the turn writes.
    return (
        message.env[MODEL_IR_ATTACHMENT]
        .sudo()
        .create(
            [
                {"name": name, "raw": raw, "mimetype": mimetype, "res_model": message._name, "res_id": message.id}
                for name, raw, mimetype in files
            ]
        )
    )


def keep_message(messages, conversation, text, images, references=(), documents=(), device=None, key=None):
    """Keep the person's message, its images, its documents and the records it names in the conversation, which it
    names while it has no title of its own. A message sent from a phone keeps the phone and its Idempotency-Key, once
    per key: a second request with the same key at once raises ConcurrencyError."""
    env = messages.env
    conversation._title_from(text or (env._("Image") if images else env._("File")))
    conversation.last_used_at = fields.Datetime.now()
    values = {
        "conversation_id": conversation.id,
        "role": ROLE_PERSON,
        "text": text,
        "references": list(references) or False,
    }
    message = messages._create_once(device, key, values) if device else messages.create(values)
    if images:
        message.image_ids = attached(message, images)
    if documents:
        message.file_ids = attached(message, documents)
    return message
