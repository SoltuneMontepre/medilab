"""The reviewer's check of a help answer: one call to a small model, which names the sentences that state a fact about
MediLab no source of the turn supports. The answer comes as the input of one forced tool, the way Amazon Nova gives
structured output through Converse. Unverified against Bedrock: no key was at hand when it was written."""

import json
import logging

from botocore.exceptions import BotoCoreError, ClientError

from odoo.addons.sol_assistant.services.bedrock_client import AssistantUnavailable, unavailable
from odoo.addons.sol_assistant.services.lookup import fold
from odoo.addons.sol_assistant.services.parts.shape import Failure, sentence_list

_logger = logging.getLogger(__name__)

RULE_UNSUPPORTED = "unsupported"
REVIEW_TOOL = "report_unsupported"
REVIEW_TOKENS = 1000
SYSTEM = (
    "You check a reply of MediLab's assistant against the sources it was given: parts of MediLab's guide and the "
    "answers of MediLab's operations. A sentence is unsupported when it states a fact about MediLab, such as a rule, a "
    "step, a screen, a field, a status, a number or who does what, that no source states or plainly implies. A "
    "sentence that only greets, offers help or asks a question is supported. Copy each unsupported sentence exactly as "
    "the reply writes it, and give in a few words what no source says. Report with report_unsupported, with an empty "
    "list when every sentence is supported."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "unsupported": {
            "type": "array",
            "description": "The sentences of the reply that no source supports.",
            "items": {
                "type": "object",
                "properties": {
                    "sentence": {"type": "string", "description": "The sentence, copied exactly from the reply."},
                    "reason": {"type": "string", "description": "What no source says, in a few words."},
                },
                "required": ["sentence", "reason"],
            },
        }
    },
    "required": ["unsupported"],
}


def review_request(model, text, sources):
    """The Converse request of the review: the sources and the reply in one message, the tool forced, and greedy
    decoding, which Amazon Nova's guide advises for tool calls.

    Example: review_request("global.amazon.nova-2-lite-v1:0", "A task has a deadline.", [{"id": "tasks", "text":
    "..."}])["toolConfig"]["toolChoice"] is {"tool": {"name": "report_unsupported"}}."""
    given = "\n\n".join(f'<source id="{source["id"]}">\n{source["text"]}\n</source>' for source in sources)
    return {
        "modelId": model,
        "system": [{"text": SYSTEM}],
        "messages": [{"role": "user", "content": [{"text": f"{given}\n\n<reply>\n{text}\n</reply>"}]}],
        "inferenceConfig": {"maxTokens": REVIEW_TOKENS, "temperature": 0},
        "additionalModelRequestFields": {"inferenceConfig": {"topK": 1}},
        "toolConfig": {
            "tools": [
                {
                    "toolSpec": {
                        "name": REVIEW_TOOL,
                        "description": "Report the sentences of the reply that no source supports.",
                        "inputSchema": {"json": SCHEMA},
                    }
                }
            ],
            "toolChoice": {"tool": {"name": REVIEW_TOOL}},
        },
    }


def ask(client, request, timeout):
    """The one call that reaches Bedrock, which tests replace: the forced tool's input as the model wrote it, or None
    when the model wrote none. It raises AssistantUnavailable when Bedrock does not answer.

    Example: ask(client, request, 20) is '{"unsupported": []}'."""
    # The client's own send, which holds the key: its converse_stream takes no tool choice.
    response = client._send(request, timeout)  # noqa: SLF001
    written, called = "", False
    try:
        for event in response["stream"]:
            start = event.get("contentBlockStart", {}).get("start", {})
            if start.get("toolUse", {}).get("name") == REVIEW_TOOL:
                called = True
            delta = event.get("contentBlockDelta", {}).get("delta", {})
            if called and "toolUse" in delta:
                written += delta["toolUse"].get("input", "")
    except (ClientError, BotoCoreError) as error:
        raise unavailable(error) from None
    return written if called else None


def matched(sentence, sentences):
    """The reply's own sentence the reviewer copied, compared folded; None for one the reply does not have."""
    copied = fold(sentence).strip(" .!?")
    if not copied:
        return None
    return next((own for own in sentences if copied in fold(own)), None)


def review(client, model, text, sources, timeout):
    """The sentences of a reply that state a fact about MediLab no source supports, each a Failure of the rule
    unsupported with the reviewer's reason as its note. An empty list when the call fails or its answer does not
    parse; the reason is logged, never the text.

    Example: review(client, "global.amazon.nova-2-lite-v1:0", "Only the lab head signs results.", [{"id":
    "signing", "text": "..."}], 20) is [Failure("unsupported", "Only the lab head signs results.", "...")]."""
    if not (text or "").strip():
        return []
    try:
        written = ask(client, review_request(model, text, sources), timeout)
    except AssistantUnavailable as error:
        _logger.info("Assistant review not made: %s", error)
        return []
    if written is None:
        _logger.info("Assistant review not made: the reviewer called no tool")
        return []
    try:
        found = json.loads(written).get("unsupported")
    except (ValueError, AttributeError):
        _logger.info("Assistant review not made: its answer is not JSON")
        return []
    if not isinstance(found, list):
        _logger.info("Assistant review not made: its answer has no list")
        return []
    sentences = sentence_list(text)
    failures = []
    for entry in found:
        own = matched(entry.get("sentence", ""), sentences) if isinstance(entry, dict) else None
        failure = own and Failure(RULE_UNSUPPORTED, own, str(entry.get("reason", "")))
        if failure and failure not in failures:
            failures.append(failure)
    return failures
