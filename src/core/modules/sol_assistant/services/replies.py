"""A conversation as the panel shows it, for the web's routes and Medilab Mobile's: its details, and its stored
messages as the same events a turn streams, which the panel builds the replies from."""

from odoo import fields

from odoo.addons.sol_assistant.constants.assistant import ROLE_OPERATION, ROLE_PERSON
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_MESSAGE
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.operations import declared_name, declared_operations
from odoo.addons.sol_assistant.services.records import chips, kept_records
from odoo.addons.sol_assistant.services.turn import events


def conversation_values(conversation):
    return {
        "id": conversation.id,
        "title": conversation.title,
        "mode": conversation.mode,
        "last_used_at": fields.Datetime.to_string(conversation.last_used_at),
    }


def replayed(env, messages):
    """The events of stored messages: each message of the person, then one reply for all the rounds of its turn. A
    call that was never answered, such as one of a stopped turn, is left out."""
    operations = declared_operations()
    labels = {}
    unknown = (env._("Looking something up"), env._("Looked something up"))
    stored = [answer for message in messages for answer in message.answers or ()]
    now = actions.current(env, stored)
    answers = {answer["id"]: actions.answer_now(answer, now) for answer in stored}
    replay, replying = [], False
    for message in messages:
        if message.role == ROLE_PERSON:
            images = [{"id": image.id, "name": image.name} for image in message.image_ids.sorted("id")]
            at = fields.Datetime.to_string(message.create_date)
            named = chips(env, kept_records(env, message.references))
            files = [
                {"id": file.id, "name": file.name, "mimetype": file.mimetype, "size": file.file_size}
                for file in message.file_ids.sorted("id")
            ]
            replay.append(events.person(message.id, message.text or "", images, at, message.action_id.id, named, files))
            replying = False
            continue
        if message.role == ROLE_OPERATION:
            continue
        if not replying:
            replay.append(events.reply(message.id, fields.Datetime.to_string(message.create_date)))
            replying = True
        if message.text:
            replay.append(events.text(message.text))
        for call in message.calls or ():
            answer = answers.get(call["id"])
            if answer is None:
                continue
            call = {**call, "operation": declared_name(call["operation"])}
            operation = operations.get(call["operation"])
            if call["operation"] not in labels:
                labels[call["operation"]] = operation.labels_in(env) if operation else unknown
            replay += events.call_started(operation, call, labels[call["operation"]])
            shown = chips(env, kept_records(env, answer.get("records")), facts=True)
            replay += events.call_answered(operation, call, labels[call["operation"]], answer, shown)
    return replay


def conversation_read(env, conversation):
    """The conversation's details and the events of its messages."""
    messages = env[MODEL_ASSISTANT_MESSAGE].search([("conversation_id", "=", conversation.id)])
    return {**conversation_values(conversation), "events": replayed(env, messages)}
