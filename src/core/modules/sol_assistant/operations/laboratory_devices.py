"""The assistant's releasing of a stuck file lock and revoking of a computer or a phone, by their buttons' methods. A
lock is released as an administrator of its folder; a person revokes their own devices, and someone else's with the
edit permission of devices."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.services.document_reads import find_any, row
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.read_specs import REQUESTS_SAMPLES
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label, warning
from odoo.addons.sol_laboratory.constants.laboratory_files import FOLDER_ADMINISTER
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_DEVICE, MODEL_LABORATORY_FILE_LOCK

_lt = LazyTranslate(__name__)

ACTIVE = "active"
REVOKED = "revoked"

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_LABORATORY_FILE_LOCK, name)
        for name in (
            "file_id",
            "folder_id._check_folder_access",
            "status",
            "user_id",
            "released_at",
            "_in_force",
            "action_release",
        )
    ),
    *(
        (MODEL_LABORATORY_DEVICE, name)
        for name in ("name", "user_id", "platform", "status", "revoked_at", "_check_permission", "action_revoke")
    ),
]


def id_schema(argument, description):
    return {
        "type": "object",
        "properties": {argument: {"type": "integer", "description": description}},
        "required": [argument],
        "additionalProperties": False,
    }


def releasable(env, arguments):
    """The lock once the person administers its folder and it is still active."""
    lock = find_any(env, MODEL_LABORATORY_FILE_LOCK, arguments["lock_id"])
    lock.folder_id._check_folder_access(FOLDER_ADMINISTER)
    if lock.status != ACTIVE:
        raise OperationRefused(env._("Only an active lock can be released."))
    return lock


def release_summary(env, arguments):
    lock = releasable(env, arguments)
    if lock._in_force():
        after = "released"
        warnings = [warning(env._("%s may lose changes not uploaded yet; tell them first.", lock.user_id.name))]
    else:
        after = "expired"
        warnings = [warning(env._("The lock has already expired; it is recorded as expired."))]
    return fields_summary(
        lock,
        [
            change(
                env._("Status"),
                selection_label(lock, "status", lock.status),
                selection_label(lock, "status", after),
            )
        ],
        warnings=warnings,
    )


@assistant_operation(
    "file_lock.release",
    "Release a lock someone left on a laboratory file, as an administrator of its folder does: the file can be "
    "edited again. A lock already past its expiry is recorded as expired.",
    id_schema("lock_id", "The file lock's id"),
    TIER_CONFIRM,
    category=REQUESTS_SAMPLES,
    summary=release_summary,
    label=_lt("Releasing a file lock"),
    done_label=_lt("Released a file lock"),
    available=lambda env: env[MODEL_LABORATORY_FILE_LOCK].has_access("read"),
    records=lambda env, arguments, data: [env[MODEL_LABORATORY_FILE_LOCK].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._("The lock on %s was released.", data["file"]),
)
def release_lock(env, arguments):
    lock = releasable(env, arguments)
    lock.action_release()
    return {**row(lock, ("status", "user_id", "released_at"), True), "file": lock.file_id.display_name}


def revocable(env, arguments):
    """The device once the person may revoke it and it is not revoked yet."""
    device = find_any(env, MODEL_LABORATORY_DEVICE, arguments["device_id"])
    if device.user_id != env.user:
        device._check_permission("edit")
    if device.revoked_at:
        raise OperationRefused(env._("%s is already revoked.", device.name))
    return device


def revoke_summary(env, arguments):
    device = revocable(env, arguments)
    return fields_summary(
        device,
        [
            change(
                env._("Status"),
                selection_label(device, "status", device.status),
                selection_label(device, "status", REVOKED),
            )
        ],
        warnings=[
            warning(
                env._(
                    "This installation can never sign in again; its person keeps their folders and signs in anew "
                    "from another installation."
                )
            )
        ],
    )


@assistant_operation(
    "laboratory_device.revoke",
    "Revoke a computer running Medilab Sync or a phone running Medilab Mobile for good, as its Revoke button does: "
    "its key stops at once and the installation never signs in again. A person revokes their own devices; someone "
    "else's needs the edit permission of devices.",
    id_schema("device_id", "The device's id"),
    TIER_CONFIRM,
    category=REQUESTS_SAMPLES,
    summary=revoke_summary,
    label=_lt("Revoking a device"),
    done_label=_lt("Revoked a device"),
    available=lambda env: env[MODEL_LABORATORY_DEVICE].has_access("read"),
    records=lambda env, arguments, data: [env[MODEL_LABORATORY_DEVICE].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._("%s was revoked.", data["name"]),
)
def revoke_device(env, arguments):
    device = revocable(env, arguments)
    device.action_revoke()
    return row(device, ("name", "user_id", "platform", "status", "revoked_at"), True)
