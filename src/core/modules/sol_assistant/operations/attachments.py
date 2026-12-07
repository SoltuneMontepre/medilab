"""The assistant's attaching of a file the person sent in the chat to a record, at a place the record's own screen
has."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODEL_INVOICE, MODEL_PAYMENT, MODEL_SUPPORT_REQUEST
from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.constants.lookup import LOOKUP_KINDS
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts import attach
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_TEST

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    (MODEL_SAMPLE, "_may_add_photos"),
    (MODEL_SAMPLE, "action_attach_photo"),
]

# The kinds of record a file is attached to, by the word the model uses: those record.find finds as one document
# type, and those the operations of their area give by id.
ATTACH_KINDS = {
    **{kind: models[0] for kind, models in LOOKUP_KINDS.items() if len(models) == 1},
    "sample_test": MODEL_SAMPLE_TEST,
    "payment": MODEL_PAYMENT,
    "invoice": MODEL_INVOICE,
    "support_request": MODEL_SUPPORT_REQUEST,
}


def target(env, arguments):
    """The record named, the place chosen and the files to attach: the place the record has when it has one and none
    is named, and the images of the person's latest message when no file is named."""
    model = ATTACH_KINDS[arguments["kind"]]
    if model not in env:
        raise OperationRefused(env._("There is no such record here."))
    record = find_readable(env, model, arguments["record_id"])
    found = attach.places(env, record)
    place = arguments.get("place") or (found[0]["place"] if len(found) == 1 else "")
    if found and not place:
        raise OperationRefused(
            env._(
                "%(record)s takes a file in several places; ask the person which: %(places)s.",
                record=record.display_name,
                places=", ".join(item["label"] for item in found),
            )
        )
    files = arguments.get("attachment_ids") or attach.latest_files(env).ids
    return record, place, files


def attached(env, arguments, data):
    """The record and the files it holds now."""
    record = env[data["model"]].browse(data["id"])
    names = ", ".join(data["files"])
    if len(data["files"]) == 1:
        return env._("%(file)s was attached to %(record)s.", file=names, record=record.display_name)
    return env._(
        "%(count)s files were attached to %(record)s: %(files)s.",
        count=len(data["files"]),
        record=record.display_name,
        files=names,
    )


@assistant_operation(
    "record.attach",
    "Attach a file the person sent in this chat, such as a photo of a bank slip, to a record they may add files to: "
    "a sample's photos, or the attachments of a record whose form has them. Name the record by its kind and its id, "
    "from the operation that found it. Leave attachment_ids out for the images of the person's latest message; only "
    "a file the person sent in the chat can be attached.",
    {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(ATTACH_KINDS)},
            "record_id": {"type": "integer", "description": "The record's id"},
            "place": {
                "type": "string",
                "enum": [attach.PLACE_PHOTOS, attach.PLACE_ATTACHMENTS],
                "description": "photos for a sample's photos, attachments otherwise; the record's only place when "
                "left out",
            },
            "attachment_ids": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "The ids of the files of the person's messages; their latest images when left out",
            },
        },
        "required": ["kind", "record_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY_ALWAYS,
    summary=lambda env, arguments: attach.summary(env, *target(env, arguments)),
    label=_lt("Attaching a file"),
    done_label=_lt("Attached a file"),
    records=lambda env, arguments, data: [env[data["model"]].browse(data["id"])],
    confirmation=attached,
)
def attach_files(env, arguments):
    record, place, files = target(env, arguments)
    stored = attach.attach(env, record, place, files)
    return {
        "model": record._name,
        "id": record.id,
        "name": record.display_name,
        "place": place,
        "files": [item["name"] for item in stored[1:]],
    }
