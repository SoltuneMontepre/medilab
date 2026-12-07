"""One call of the model, streamed: its text is passed on as it is written, and its calls, why it stopped and the
tokens it used are collected."""

import time
from dataclasses import dataclass, field

from odoo.addons.sol_assistant.services.bedrock_client import STOP_CALLS
from odoo.addons.sol_assistant.services.turn import events

NO_USAGE = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}


@dataclass
class Round:
    """What the model answered in one call. `stop` is None when the turn's time ran out while it answered."""

    text: list[str] = field(default_factory=list)
    calls: list[dict] = field(default_factory=list)
    stop: str | None = None
    usage: dict = field(default_factory=lambda: dict(NO_USAGE))

    @property
    def calls_operations(self):
        return self.stop == STOP_CALLS and bool(self.calls)


def stream_round(client, system, messages, operations, timeout, deadline):
    """Yield the text events of one call of the model and return its Round."""
    answered = Round()
    for event in client.converse_stream(system, messages, operations, timeout):
        if "text" in event:
            answered.text.append(event["text"])
            yield events.text(event["text"])
        elif "call" in event:
            answered.calls.append(event["call"])
        elif "stop" in event:
            answered.stop = event["stop"]
        elif "usage" in event:
            answered.usage = {**NO_USAGE, **event["usage"]}
        if time.monotonic() >= deadline:
            answered.stop = None
            break
    return answered
