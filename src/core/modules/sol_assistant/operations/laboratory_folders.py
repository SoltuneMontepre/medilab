"""The assistant's changes to laboratory folders, by the methods their buttons and the laboratory files API call, which
check the person's access to the folder itself: create a sample's folders, add and remove a member, turn a folder off
and on, archive it and change its owner. Each summary runs the same access check first, so a person who may not do it
gets no card. A folder or a file is never deleted, and no content is read or uploaded."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.services.document_reads import find_any, row
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.read_specs import REQUESTS_SAMPLES
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label, warning
from odoo.addons.sol_laboratory.constants.laboratory_files import FOLDER_ADMINISTER, FOLDER_SHARE, OWNER_ROLE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_FOLDER,
    MODEL_LABORATORY_FOLDER_MEMBER,
    MODEL_PERSON,
    MODEL_SAMPLE,
)

_lt = LazyTranslate(__name__)

FOLDER_FIELDS = ("name", "status", "owner_id", "sample_id", "category", "archived_at", "retention_until")
ARCHIVED = "archived"

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_LABORATORY_FOLDER, name)
        for name in (
            *FOLDER_FIELDS,
            "member_ids",
            "_has_permission",
            "_checked_for",
            "_check_folder_access",
            "_add_member",
            "action_turn_off",
            "action_turn_on",
            "action_archive_folder",
        )
    ),
    *((MODEL_LABORATORY_FOLDER_MEMBER, name) for name in ("user_id", "role", "_check_eligible", "_check_permission")),
    (MODEL_PERSON, "user_id"),
    *((MODEL_SAMPLE, name) for name in ("_check_can_create_laboratory_folders", "action_create_laboratory_folders")),
]


def schema(*arguments):
    """The arguments, each a record's id."""
    return {
        "type": "object",
        "properties": {name: {"type": "integer", "description": description} for name, description in arguments},
        "required": [name for name, _description in arguments],
        "additionalProperties": False,
    }


FOLDER_ID = ("folder_id", "The laboratory folder's id")
PERSON_ID = ("person_id", "The person's id")


def uses_folders(env):
    return env[MODEL_LABORATORY_FOLDER]._has_permission("read")


def folder_answer(folder):
    return row(folder, FOLDER_FIELDS, True)


def folder_chip(env, arguments, data):
    return [env[MODEL_LABORATORY_FOLDER].browse(data["id"])]


def checked(env, folder_id, access):
    """The folder once the person may do the access with it, as the API checks it; a folder they may not read is not
    found."""
    return env[MODEL_LABORATORY_FOLDER]._checked_for(folder_id, access)


def user_of(env, arguments):
    """The user of the person the change names, who must have one to be a member or an owner."""
    person = find_any(env, MODEL_PERSON, arguments["person_id"])
    if not person.user_id:
        raise OperationRefused(env._("This person cannot be added to the folder."))
    return person, person.user_id


def member_names(folder):
    # sudo: the members of a folder, which the folder's own Members list shows to whoever may share it.
    return ", ".join(folder.sudo().member_ids.user_id.mapped("name"))


def sample_folders(env, sample):
    return env[MODEL_LABORATORY_FOLDER].search([("sample_id", "=", sample.id)])


def create_folders_summary(env, arguments):
    sample = find_any(env, MODEL_SAMPLE, arguments["sample_id"])
    sample._check_can_create_laboratory_folders()
    existing = sample_folders(env, sample)
    return fields_summary(
        sample,
        [change(env._("Folders"), ", ".join(existing.mapped("display_name")), env._("Raw data and result folders"))],
        warnings=[warning(env._("Only the folders the sample does not have yet are added, owned by you."))],
    )


@assistant_operation(
    "sample.create_folders",
    "Create a sample's raw-data and result folders, as its Create Folders button does: only those it does not have "
    "yet, owned by the person. Refused for a person of a department that does not test the sample.",
    schema(("sample_id", "The sample's id")),
    TIER_WRITE,
    category=REQUESTS_SAMPLES,
    summary=create_folders_summary,
    label=_lt("Creating a sample's folders"),
    done_label=_lt("Created a sample's folders"),
    available=lambda env: env[MODEL_LABORATORY_FOLDER]._has_permission("create"),
    records=lambda env, arguments, data: [
        env[MODEL_LABORATORY_FOLDER].browse([item["id"] for item in data["folders"]])
    ],
    confirmation=lambda env, arguments, data: env._("The folders of %s are ready.", data["name"]),
)
def create_folders(env, arguments):
    sample = find_any(env, MODEL_SAMPLE, arguments["sample_id"])
    sample.action_create_laboratory_folders()
    return {
        "id": sample.id,
        "name": sample.display_name,
        "folders": [folder_answer(folder) for folder in sample_folders(env, sample)],
    }


def add_summary(env, arguments):
    folder = checked(env, arguments["folder_id"], FOLDER_SHARE)
    _person, user = user_of(env, arguments)
    # sudo: who may be a member, as adding one checks it with full rights.
    env[MODEL_LABORATORY_FOLDER_MEMBER].sudo()._check_eligible({user.id})
    before = member_names(folder)
    return fields_summary(folder, [change(env._("Members"), before, ", ".join(filter(None, [before, user.name])))])


@assistant_operation(
    "folder_member.add",
    "Add a person as a member of a laboratory folder, as its owner or an administrator does in Medilab Sync. A person "
    "who cannot be a member is refused with one message that gives no reason; an archived folder takes no member.",
    schema(FOLDER_ID, PERSON_ID),
    TIER_CONFIRM,
    category=REQUESTS_SAMPLES,
    summary=add_summary,
    label=_lt("Adding a folder member"),
    done_label=_lt("Added a folder member"),
    available=uses_folders,
    records=folder_chip,
    confirmation=lambda env, arguments, data: env._(
        "%(person)s is a member of %(folder)s.", person=data["member"], folder=data["name"]
    ),
)
def add_member(env, arguments):
    folder = checked(env, arguments["folder_id"], FOLDER_SHARE)
    _person, user = user_of(env, arguments)
    member = folder._add_member(user.id)
    return {**folder_answer(folder), "member": member.user_id.name}


def member_row(env, folder, user):
    # sudo: the folder's member rows, as the API's removal finds them once the person may share the folder.
    member = folder.sudo().member_ids.filtered(lambda item: item.user_id == user)
    if not member:
        raise OperationRefused(env._("%s is not a member of this folder.", user.name))
    if member.role == OWNER_ROLE:
        raise OperationRefused(
            env._("The owner of a folder cannot be removed from it; an administrator changes its owner.")
        )
    return member


def removable(env, arguments):
    """The folder and the member row to remove: on an archived folder through the Folder Members list, which needs
    the delete permission; otherwise as the API removes it, once the person may share the folder."""
    folder = find_any(env, MODEL_LABORATORY_FOLDER, arguments["folder_id"])
    _person, user = user_of(env, arguments)
    if folder.status == ARCHIVED:
        member = member_row(env, folder, user).with_env(env)
        member.check_access("unlink")
        member._check_permission("delete")
        return folder, member
    folder = checked(env, folder.id, FOLDER_SHARE)
    return folder, member_row(env, folder, user)


def remove_summary(env, arguments):
    folder, member = removable(env, arguments)
    before = member_names(folder)
    after = ", ".join(name for name in folder.sudo().member_ids.user_id.mapped("name") if name != member.user_id.name)
    return fields_summary(
        folder,
        [change(env._("Members"), before, after)],
        warnings=[
            warning(
                env._(
                    "Their uploads to the folder stop at once and their pending files pause; nothing on their "
                    "computer is deleted."
                )
            )
        ],
    )


@assistant_operation(
    "folder_member.remove",
    "Remove a member from a laboratory folder, as its owner or an administrator does: their uploads stop at once, "
    "their pending files pause and nothing on their computer is deleted. The owner's row is never removed.",
    schema(FOLDER_ID, PERSON_ID),
    TIER_CONFIRM,
    category=REQUESTS_SAMPLES,
    summary=remove_summary,
    label=_lt("Removing a folder member"),
    done_label=_lt("Removed a folder member"),
    available=uses_folders,
    records=folder_chip,
    confirmation=lambda env, arguments, data: env._(
        "%(person)s was removed from %(folder)s.", person=data["member"], folder=data["name"]
    ),
)
def remove_member(env, arguments):
    folder, member = removable(env, arguments)
    name = member.user_id.name
    member.unlink()
    return {**folder_answer(folder), "member": name}


def administered(env, arguments):
    folder = find_any(env, MODEL_LABORATORY_FOLDER, arguments["folder_id"])
    folder._check_folder_access(FOLDER_ADMINISTER)
    return folder


def status_summary(env, arguments, after, warnings):
    folder = administered(env, arguments)
    return fields_summary(
        folder,
        [
            change(
                env._("Status"),
                selection_label(folder, "status", folder.status),
                selection_label(folder, "status", after),
            )
        ],
        warnings=warnings,
    )


def declare_status(verb, method, after, description, label, done_label, confirmation, warnings=lambda env: []):
    """Register a button of the folder that changes its status, which checks the administer access itself."""

    @assistant_operation(
        f"laboratory_folder.{verb}",
        description,
        schema(FOLDER_ID),
        TIER_CONFIRM,
        category=REQUESTS_SAMPLES,
        summary=lambda env, arguments: status_summary(env, arguments, after, warnings(env)),
        label=label,
        done_label=done_label,
        available=uses_folders,
        records=folder_chip,
        confirmation=confirmation,
    )
    def change_status(env, arguments):
        folder = administered(env, arguments)
        getattr(folder, method)()
        return folder_answer(folder)


declare_status(
    "turn_off",
    "action_turn_off",
    "turned_off",
    "Turn a laboratory folder off, as an administrator: nobody uploads to it, and its members still download from it.",
    _lt("Turning a folder off"),
    _lt("Turned a folder off"),
    lambda env, arguments, data: env._("Folder %s was turned off.", data["name"]),
)
declare_status(
    "turn_on",
    "action_turn_on",
    "in_use",
    "Turn a laboratory folder that was turned off on again, as an administrator. An archived folder stays archived.",
    _lt("Turning a folder on"),
    _lt("Turned a folder on"),
    lambda env, arguments, data: env._("Folder %s was turned on.", data["name"]),
)
declare_status(
    "archive",
    "action_archive_folder",
    ARCHIVED,
    "Archive a laboratory folder for good, as an administrator: from then on it is only read, and it keeps its files "
    "and versions until its retention date. There is no unarchiving.",
    _lt("Archiving a folder"),
    _lt("Archived a folder"),
    lambda env, arguments, data: env._("Folder %s was archived.", data["name"]),
    lambda env: [
        warning(env._("An archived folder is never unarchived; it keeps its files until its retention date."))
    ],
)


def owner_summary(env, arguments):
    folder = administered(env, arguments)
    _person, user = user_of(env, arguments)
    return fields_summary(
        folder,
        [change(folder._fields["owner_id"]._description_string(env), folder.owner_id.name, user.name)],
        warnings=[warning(env._("The previous owner stays a member of the folder."))],
    )


@assistant_operation(
    "laboratory_folder.change_owner",
    "Make another person the owner of a laboratory folder, as an administrator does on the folder's form; the "
    "previous owner stays a member. An archived folder keeps its owner.",
    schema(FOLDER_ID, PERSON_ID),
    TIER_CONFIRM,
    category=REQUESTS_SAMPLES,
    summary=owner_summary,
    label=_lt("Changing a folder's owner"),
    done_label=_lt("Changed a folder's owner"),
    available=uses_folders,
    records=folder_chip,
    confirmation=lambda env, arguments, data: env._("%s has a new owner.", data["name"]),
)
def change_owner(env, arguments):
    folder = administered(env, arguments)
    _person, user = user_of(env, arguments)
    folder.write({"owner_id": user.id})
    return folder_answer(folder)
