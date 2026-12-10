"""Administrators reading and deciding the requests people send for more of the assistant than their daily limit,
through the buttons of the request's form: start the person's count of the day again, set their own daily limit, or
decline with a reason."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.limits import REQUEST_DECLINED, REQUEST_GRANTED, REQUEST_REQUESTED
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_LIMIT_REQUEST
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label

_lt = LazyTranslate(__name__)

CATEGORY = "help"

# The model methods and fields these operations rely on.
USES = [
    (MODEL_ASSISTANT_LIMIT_REQUEST, "action_grant_reset"),
    (MODEL_ASSISTANT_LIMIT_REQUEST, "action_grant_limit"),
    (MODEL_ASSISTANT_LIMIT_REQUEST, "action_decline"),
    (MODEL_ASSISTANT_LIMIT_REQUEST, "_has_permission"),
    (MODEL_ASSISTANT_LIMIT_REQUEST, "state"),
    (MODEL_ASSISTANT_LIMIT_REQUEST, "granted_limit"),
    (MODEL_ASSISTANT_LIMIT_REQUEST, "decline_reason"),
]

REQUEST_ARGUMENT = {"type": "integer", "description": "The request's id, from assistant_limit.requests"}


def decides(env):
    """Whether the person may decide requests for more of the assistant."""
    return env[MODEL_ASSISTANT_LIMIT_REQUEST]._has_permission("edit")


def request_detail(request):
    return {
        "id": request.id,
        "person": request.user_id.name,
        "day": request.day.isoformat(),
        "used_tokens": request.used_tokens,
        "daily_limit": request.limit_tokens,
        "reason": request.reason or "",
        "state": request.state,
        "decision": request.decision or "",
        "decline_reason": request.decline_reason or "",
    }


def open_request(env, arguments):
    """The request, refused unless it still waits for a decision."""
    request = find_readable(env, MODEL_ASSISTANT_LIMIT_REQUEST, arguments["request_id"])
    if request.state != REQUEST_REQUESTED:
        raise OperationRefused(env._("%s's request was already decided.", request.user_id.name))
    return request


def the_request(env, arguments, _data):
    return [env[MODEL_ASSISTANT_LIMIT_REQUEST].browse(arguments["request_id"])]


def granted(env, request):
    return change(
        env._("Status"),
        selection_label(request, "state", REQUEST_REQUESTED),
        selection_label(request, "state", REQUEST_GRANTED),
    )


@assistant_operation(
    "assistant_limit.requests",
    "List the requests people sent for more of the assistant than their daily limit, the open ones by default: who "
    "asked, for which day, what they had used of which limit, and why.",
    {
        "type": "object",
        "properties": {
            "state": {
                "type": "string",
                "enum": [REQUEST_REQUESTED, REQUEST_GRANTED, REQUEST_DECLINED],
                "description": "Only the requests in this state; requested, waiting for a decision, by default",
            }
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading the requests for more of the assistant"),
    done_label=_lt("Read the requests for more of the assistant"),
    available=decides,
    records=lambda env, arguments, data: [
        env[MODEL_ASSISTANT_LIMIT_REQUEST].browse([found["id"] for found in data["requests"]])
    ],
)
def list_requests(env, arguments):
    found = env[MODEL_ASSISTANT_LIMIT_REQUEST].search(
        [("state", "=", arguments.get("state") or REQUEST_REQUESTED)], limit=50
    )
    return {"requests": [request_detail(request) for request in found]}


def reset_summary(env, arguments):
    request = open_request(env, arguments)
    return fields_summary(
        request, [granted(env, request), change(env._("Today's count"), str(request.used_tokens), "0")]
    )


@assistant_operation(
    "assistant_limit.reset",
    "Grant a request for more of the assistant by starting the person's count of the day again, so they have their "
    "whole daily limit again until the count starts again at midnight. Their own limit does not change. The person "
    "is notified.",
    {
        "type": "object",
        "properties": {"request_id": REQUEST_ARGUMENT},
        "required": ["request_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=reset_summary,
    category=CATEGORY,
    label=_lt("Starting a person's count of the assistant again"),
    done_label=_lt("Started a person's count of the assistant again"),
    available=decides,
    records=the_request,
    confirmation=lambda env, arguments, data: env._(
        "%s's count of the assistant for today started again.", data["person"]
    ),
)
def reset_count(env, arguments):
    request = open_request(env, arguments)
    request.action_grant_reset()
    return request_detail(request)


def to_set(env, arguments):
    request = open_request(env, arguments)
    tokens = arguments["daily_tokens"]
    if tokens <= request.used_tokens:
        raise OperationRefused(
            env._("Set a daily limit above the %s tokens the person used today.", request.used_tokens)
        )
    return request, tokens


def limit_summary(env, arguments):
    request, tokens = to_set(env, arguments)
    return fields_summary(
        request, [granted(env, request), change(env._("Own daily limit"), str(request.limit_tokens), str(tokens))]
    )


@assistant_operation(
    "assistant_limit.set_limit",
    "Grant a request for more of the assistant by setting the person's own daily limit, in tokens, from today on. "
    "The figure must be above what they used today. The person is notified.",
    {
        "type": "object",
        "properties": {
            "request_id": REQUEST_ARGUMENT,
            "daily_tokens": {"type": "integer", "description": "The person's own daily limit, in tokens"},
        },
        "required": ["request_id", "daily_tokens"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=limit_summary,
    category=CATEGORY,
    label=_lt("Setting a person's daily limit of the assistant"),
    done_label=_lt("Set a person's daily limit of the assistant"),
    available=decides,
    records=the_request,
    confirmation=lambda env, arguments, data: env._(
        "%(person)s's own daily limit of the assistant is now %(tokens)s tokens.",
        person=data["person"],
        tokens=arguments["daily_tokens"],
    ),
)
def set_limit(env, arguments):
    request, tokens = to_set(env, arguments)
    request.granted_limit = tokens
    request.action_grant_limit()
    return request_detail(request)


def to_decline(env, arguments):
    request = open_request(env, arguments)
    reason = arguments["reason"].strip()
    if not reason:
        raise OperationRefused(env._("Give the reason the request is declined; the person is told it."))
    return request, reason


def decline_summary(env, arguments):
    request, reason = to_decline(env, arguments)
    return fields_summary(
        request,
        [
            change(
                env._("Status"),
                selection_label(request, "state", REQUEST_REQUESTED),
                selection_label(request, "state", REQUEST_DECLINED),
            ),
            change(env._("Reason"), "", reason),
        ],
    )


@assistant_operation(
    "assistant_limit.decline",
    "Decline a request for more of the assistant, with the reason in the administrator's words, which the person is "
    "told.",
    {
        "type": "object",
        "properties": {
            "request_id": REQUEST_ARGUMENT,
            "reason": {"type": "string", "description": "Why the request is declined, as the administrator wrote it"},
        },
        "required": ["request_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=decline_summary,
    category=CATEGORY,
    label=_lt("Declining a request for more of the assistant"),
    done_label=_lt("Declined a request for more of the assistant"),
    available=decides,
    records=the_request,
    confirmation=lambda env, arguments, data: env._(
        "%s's request for more of the assistant was declined.", data["person"]
    ),
)
def decline_request(env, arguments):
    request, reason = to_decline(env, arguments)
    request.decline_reason = reason
    request.action_decline()
    return request_detail(request)
