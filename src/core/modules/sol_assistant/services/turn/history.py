"""The conversation as the model is given it: read once at the start of a turn, then grown in memory with each round.

Only the latest turns are given, and an operation's long answer of an earlier turn is replaced by a note. The start of
the history stays the same from one call to the next, so the prompt cache serves it: a cache point ends the earlier
turns, and another the latest message of the turn."""

import json
import math

from odoo.addons.sol_assistant.constants.assistant import (
    ANSWER_KEPT_CHARS,
    HISTORY_STEP,
    HISTORY_TURNS,
    IMAGE_FORMATS,
    IMAGES_PER_TURN,
    ROLE_ASSISTANT,
    ROLE_OPERATION,
    ROLE_PERSON,
)
from odoo.addons.sol_assistant.services.actions import answer_now
from odoo.addons.sol_assistant.services.answers import answering, asked_in
from odoo.addons.sol_assistant.services.instructions import PERSON, decided, marked, named, sent_files
from odoo.addons.sol_assistant.services.turn.intake import named_records

CACHE_POINT = {"cache_point": True}
SHORTENED = {"shortened": "This answer of an earlier turn is no longer given. Call the operation again if you need it."}


def kept_from(roles):
    """The index of the first message given: the start of one of the latest HISTORY_TURNS turns, moved
    HISTORY_STEP turns at a time."""
    starts = [index for index, role in enumerate(roles) if role == ROLE_PERSON]
    left_out = len(starts) - HISTORY_TURNS
    if left_out <= 0:
        return 0
    return starts[min(len(starts) - 1, HISTORY_STEP * math.ceil(left_out / HISTORY_STEP))]


def shortened(answer):
    """An answer of an earlier turn, with its data replaced by a note when it is long."""
    if "data" in answer and len(json.dumps(answer["data"], default=str)) > ANSWER_KEPT_CHARS:
        return {**answer, "data": SHORTENED}
    return answer


class History:
    """The messages the model is given in a turn, in the assistant's own shape."""

    def __init__(self, messages, context, actions=None):
        """Read the conversation's messages, the latest being the person's message of this turn, which starts with
        the turn's context. An answer that kept an action is given with the action as it is now, `actions` by id."""
        roles = [message.role for message in messages]
        kept = messages[kept_from(roles) :].with_prefetch()
        # Only the latest images are given again; an older one is named instead.
        sent = set(sorted(kept.image_ids.ids)[-IMAGES_PER_TURN:])
        answered = {answer["id"] for message in kept for answer in message.answers or ()}
        self.messages = []
        # The question the latest operation message asked, which the person's next message answers.
        asked = None
        for message in kept:
            current = message == kept[-1]
            content = self.content(message, sent, answered, actions or {}, asked)
            if message.role == ROLE_OPERATION:
                asked = asked_in(message) or asked
            elif message.role == ROLE_PERSON:
                asked = None
            if current:
                content.insert(0, {"text": context})
            if content:
                self.messages.append({"role": message.role, "content": content})
        # The earlier turns end before the person's message of this turn.
        self.earlier = len(self.messages) - 1

    @staticmethod
    def content(message, sent, answered, actions, asked=None):
        """A stored message's blocks: the person's images, then what they wrote or chose as one block marked as
        theirs, with the question it answers when `asked`; the reply's text and the calls that were answered; or the
        answers, which are of an earlier turn."""
        if message.role == ROLE_OPERATION:
            return [{"answer": shortened(answer_now(answer, actions))} for answer in message.answers or ()]
        if message.role == ROLE_ASSISTANT:
            # A call left without an answer, such as one of a stopped turn, is not given again.
            calls = [{"call": call} for call in message.calls or () if call["id"] in answered]
            return [*([{"text": message.text}] if message.text else []), *calls]
        content, said = [], []
        for image in message.image_ids.sorted("id"):
            if image.id in sent:
                content.append({"image": {"format": IMAGE_FORMATS[image.mimetype], "bytes": image.raw.content}})
            else:
                said.append(message.env._("(An earlier image, %s, is no longer shown.)", image.name))
        if message.text:
            said.append(message.text)
        if message.image_ids or message.file_ids:
            said.append(sent_files(message.image_ids.sorted("id"), message.file_ids.sorted("id")))
        if message.references:
            # The person's own environment: the turn reads the messages with full rights.
            records = named_records(message.env(su=False), message.references)
            if records:
                said.append(named(records))
        if message.action_id:
            said.append(decided(message.action_id))
        if asked:
            said.append(answering(asked, message.text))
        if said:
            content.append({"text": marked(PERSON, said)})
        return content

    def add(self, role, content):
        """Add a message of this turn."""
        if content:
            self.messages.append({"role": role, "content": content})

    def for_call(self):
        """The messages of the next call of the model, with a cache point after the earlier turns and one after the
        latest message."""
        marked = {self.earlier - 1, len(self.messages) - 1} - {-1}
        return [
            {**message, "content": [*message["content"], CACHE_POINT]} if index in marked else message
            for index, message in enumerate(self.messages)
        ]
