"""Attaching a file the person sent in the chat to a record: the places a record takes a file for this person, as
its own screen has them, and the attaching itself, through the method or the write that screen uses. A file is taken
only from the person's own messages, and is stored again on the record, so the audit trail records it as a file of
that document."""

from odoo.addons.sol_assistant.constants.assistant import (
    ACTION_CONTEXT,
    CONVERSATION_CONTEXT,
    IMAGE_FORMATS,
    ROLE_PERSON,
)
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
)
from odoo.addons.sol_assistant.services.operations import OperationRefused
from odoo.addons.sol_assistant.services.records import chip
from odoo.addons.sol_laboratory.constants.medilab_mobile import PHOTO_MAX_BYTES
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ATTACHMENT, MODEL_SAMPLE

# A sample's photos, taken when it is collected or received.
PLACE_PHOTOS = "photos"
# The files of a record's conversation, on a form that has one.
PLACE_ATTACHMENTS = "attachments"
ANY_TYPE = "*/*"
SUMMARY_FILES = "files"


def has_conversation(record):
    """Whether the record's form shows its conversation, where its files are attached."""
    if not hasattr(record, "_get_thread_with_access"):
        return False
    return "<chatter" in record.get_view(view_type="form")["arch"]


def places(env, record):
    """Where the record takes a file for this person now, each as its place, its label, the types it accepts and
    whether it takes several: a sample's photos for a person who may add them, and the attachments of a record whose
    form has its conversation, for a person who may write on it. Empty when the person may not add a file to it.

    places(env, sample)  # [{"place": "photos", "label": "Photos", "accepts": ["image/gif", ...], "many": True}]
    places(env, task)  # [{"place": "attachments", "label": "Attachments", "accepts": ["*/*"], "many": True}]
    """
    record = record.with_env(env)
    if len(record) != 1 or not record._filtered_access("read"):
        return []
    found = []
    if record._name == MODEL_SAMPLE and record._may_add_photos():
        found.append(
            {
                "place": PLACE_PHOTOS,
                "label": env._("Photos"),
                "accepts": sorted(IMAGE_FORMATS),
                "many": True,
                "max_bytes": PHOTO_MAX_BYTES,
            }
        )
    # The access the conversation's own upload asks for: the right to post on the record.
    if has_conversation(record) and record._get_thread_with_access(record.id, mode=record._mail_post_access):
        found.append({"place": PLACE_ATTACHMENTS, "label": env._("Attachments"), "accepts": [ANY_TYPE], "many": True})
    return found


def conversation_of(env):
    """The conversation of the action being made, or of the call whose change is worked out; None outside a turn."""
    action_id = env.context.get(ACTION_CONTEXT)
    if action_id:
        return env[MODEL_ASSISTANT_ACTION].browse(action_id).conversation_id
    conversation_id = env.context.get(CONVERSATION_CONTEXT)
    return env[MODEL_ASSISTANT_CONVERSATION].browse(conversation_id) if conversation_id else None


def sent(messages):
    """The files the messages hold: their images and their documents."""
    return messages.image_ids | messages.file_ids


def message_files(env, attachment_ids):
    """The files named, which must each be an image or a document of a message the person wrote, in the conversation
    of the turn when there is one; any other id is refused, whoever may read it."""
    wanted = list(dict.fromkeys(attachment_ids or ()))
    if not wanted:
        raise OperationRefused(env._("There is no file to attach: the person sends it in the chat first."))
    domain = [
        ("role", "=", ROLE_PERSON),
        ("conversation_id.user_id", "=", env.uid),
        "|",
        ("image_ids", "in", wanted),
        ("file_ids", "in", wanted),
    ]
    conversation = conversation_of(env)
    if conversation:
        domain.append(("conversation_id", "=", conversation.id))
    files = sent(env[MODEL_ASSISTANT_MESSAGE].search(domain)).filtered(lambda file: file.id in wanted)
    if len(files) != len(wanted):
        raise OperationRefused(env._("Only a file the person sent in this conversation can be attached."))
    return files.sorted(lambda file: wanted.index(file.id))


def latest_files(env):
    """The files of the latest message the person sent with any, which "the photo I just sent" means."""
    domain = [
        ("role", "=", ROLE_PERSON),
        ("conversation_id.user_id", "=", env.uid),
        "|",
        ("image_ids", "!=", False),
        ("file_ids", "!=", False),
    ]
    conversation = conversation_of(env)
    if conversation:
        domain.append(("conversation_id", "=", conversation.id))
    return sent(env[MODEL_ASSISTANT_MESSAGE].search(domain, order="id desc", limit=1))


def checked(env, record, place, attachment_ids):
    """The record, the place and the files of a request to attach, refused when the person may not add a file to the
    record, the record has no such place, the place does not take a file's type or a file is too large."""
    record = record.with_env(env)
    found = places(env, record)
    if not found:
        raise OperationRefused(env._("You may not add a file to %s.", record.display_name))
    chosen = next((item for item in found if item["place"] == place), None)
    if not chosen:
        raise OperationRefused(
            env._(
                "%(record)s takes a file as: %(places)s.",
                record=record.display_name,
                places=", ".join(item["label"] for item in found),
            )
        )
    files = message_files(env, attachment_ids)
    for file in files:
        if ANY_TYPE not in chosen["accepts"] and file.mimetype not in chosen["accepts"]:
            raise OperationRefused(
                env._("%(file)s is not a type %(place)s takes.", file=file.name, place=chosen["label"])
            )
        if chosen.get("max_bytes") and file.file_size > chosen["max_bytes"]:
            raise OperationRefused(
                env._(
                    "%(file)s is larger than %(size)s MiB.", file=file.name, size=chosen["max_bytes"] // (1024 * 1024)
                )
            )
    return record, chosen, files


def summary(env, record, place, attachment_ids):
    """What attaching would do, for the card: the record, the place and each file with its name, type and size.
    Raises the refusal when the person may not, the place does not take a type or a file is too large.

    {"kind": "files", "document": {"model": "medilab.sample", "id": 3, "name": "PTN.26.12.0037"},
     "place": "photos", "label": "Photos",
     "files": [{"id": 88, "name": "slip.jpg", "mimetype": "image/jpeg", "size": 240123}]}
    """
    record, chosen, files = checked(env, record, place, attachment_ids)
    return {
        "kind": SUMMARY_FILES,
        "document": {"model": record._name, "id": record.id, "name": record.display_name},
        "place": chosen["place"],
        "label": chosen["label"],
        "files": [
            {"id": file.id, "name": file.name, "mimetype": file.mimetype, "size": file.file_size} for file in files
        ],
    }


def attach(env, record, place, attachment_ids):
    """Attach the files to the record at the place, as its screen does, and answer the record's chip followed by each
    file stored on it, as its model, id and name. A sample's photo goes through the sample's own attach method; an
    attachment is stored on the record as its conversation's upload stores it.

    attach(env, sample, "photos", [88])
    # [{"model": "medilab.sample", "id": 3, "code": "PTN.26.12.0037", ...},
    #  {"model": "ir.attachment", "id": 91, "name": "slip.jpg"}]
    """
    record, chosen, files = checked(env, record, place, attachment_ids)
    stored = env[MODEL_IR_ATTACHMENT]
    for file in files:
        if chosen["place"] == PLACE_PHOTOS:
            stored |= record.action_attach_photo(file.raw, file.name)
        else:
            stored |= upload(env, record, file)
    return [chip(record), *({"model": item._name, "id": item.id, "name": item.name} for item in stored)]


def upload(env, record, file):
    """A copy of the file stored on the record, as the upload of its conversation stores one."""
    values = {"name": file.name, "raw": file.raw, "res_model": record._name, "res_id": record.id}
    company = record._mail_get_companies()[record.id]
    if company:
        values["company_id"] = company.id
    # sudo: the conversation's upload stores the file with full rights once the person may post on the record, which
    # places() checked.
    copy = env[MODEL_IR_ATTACHMENT].sudo().create(values)
    copy._post_add_create()
    return copy.with_env(env)
