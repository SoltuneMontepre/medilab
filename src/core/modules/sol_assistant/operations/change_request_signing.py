"""Approving a change request, which only opens its own signing dialog: the person signs there. Rejecting one stays on
the change request."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_SIGN
from odoo.addons.sol_assistant.operations.change_requests import CATEGORY, REQUEST_ARGUMENTS, request_of
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.signing import signing_answer
from odoo.addons.sol_assistant.services.summaries import change, fields_summary
from odoo.addons.sol_laboratory.constants.approvals import STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_CHANGE_REQUEST, "approval_can_sign"),
    (MODEL_CHANGE_REQUEST, "document_name"),
    (MODEL_CHANGE_REQUEST, "requested_change"),
    (MODEL_CHANGE_REQUEST, "reason"),
    (MODEL_CHANGE_REQUEST, "requested_by_id"),
    (MODEL_CHANGE_REQUEST, "status"),
]


def request_to_approve(env, arguments):
    """The change request, checked as its Approve button checks it before the signing code is asked."""
    request = request_of(env, arguments["change_request_id"])
    if request.status != STATE_REQUESTED or not request.approval_can_sign:
        raise OperationRefused(env._("Change request %s does not wait for your approval.", request.code))
    return request


def approve_summary(env, arguments):
    request = request_to_approve(env, arguments)
    return fields_summary(
        request,
        [
            change(env._("Document"), "", request.document_name or ""),
            change(env._("Change"), "", request.requested_change or ""),
            change(env._("Reason"), "", request.reason or ""),
            change(env._("Requested by"), "", request.sudo().requested_by_id.name or ""),
        ],
    )


def approved(env, arguments, data):
    request = env[MODEL_CHANGE_REQUEST].browse(data["id"])
    if request.status != STATE_REQUESTED or not request.approval_can_sign:
        return env._("Change request %s was approved.", request.code)
    return env._("Sign change request %s in its signing dialog to approve it.", request.code)


@assistant_operation(
    "change_request.approve",
    "Approve one change request waiting for the person's approval. It is signed: MediLab checks it and opens the "
    "change request's signing dialog, where the person signs. Find it with change_request.waiting first. Rejecting a "
    "change request is done on the change request, not here.",
    REQUEST_ARGUMENTS,
    TIER_SIGN,
    summary=approve_summary,
    label=_lt("Approving a change request"),
    done_label=_lt("Approved a change request"),
    records=lambda env, arguments, data: [env[MODEL_CHANGE_REQUEST].browse(arguments["change_request_id"])],
    confirmation=approved,
    category=CATEGORY,
)
def approve_change_request(env, arguments):
    return signing_answer(env, request_to_approve(env, arguments))
