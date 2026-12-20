"""One call of the model, streamed: its text, its calls, why it stopped and the tokens it used are collected. The text
is not passed on as it is written: the turn checks it first."""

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


def stream_round(client, system, messages, operations, timeout, out_of_time):
    """Yield that the model writes, once it starts to, and return its Round; it stops reading the model once
    `out_of_time()` says the turn's time ran out or the person stopped it."""
    answered = Round()
    for event in client.converse_stream(system, messages, operations, timeout):
        if "text" in event:
            if not answered.text:
                yield events.writing()
            answered.text.append(event["text"])
        elif "call" in event:
            answered.calls.append(event["call"])
        elif "stop" in event:
            answered.stop = event["stop"]
        elif "usage" in event:
            answered.usage = {**NO_USAGE, **event["usage"]}
        if out_of_time():
            answered.stop = None
            break
    return answered
