"""The assistant's questions to the person, each asked with its answers, so the person answers with one click."""

from odoo.addons.sol_assistant.constants.lookup import LOOKUP_KINDS
from odoo.addons.sol_assistant.constants.operations import SHOWN_QUESTION, TIER_READ
from odoo.addons.sol_assistant.constants.questions import (
    QUESTION_KINDS,
    QUESTION_OPTIONS,
    QUESTION_RECORDS,
    QUESTION_VALUES,
    QUESTION_YES_NO,
    VALUE_TEXT,
    VALUE_TYPES,
)
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.questions import asked, question, question_records

# The kinds of record a question offers, each of one model.
RECORD_KINDS = [kind for kind, models in LOOKUP_KINDS.items() if len(models) == 1]

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


@assistant_operation(
    "question.ask",
    "Ask the person a question with its answers, which MediLab shows as buttons; the turn ends with it and their next "
    "message answers it. Ask only when the answer changes what happens next, one question at a time, and never ask "
    "in your text instead. Kinds: yes_no, such as whether to go on with a step; records, a choice among records "
    "taken from answers, given by record_kind and record_ids; values, a choice among two to five short options; "
    "value, a value the person writes, such as a reason or a deadline, with value date for a date and a short "
    "placeholder saying what is asked. Never ask to confirm a change: MediLab shows each change with Do it.",
    {
        "type": "object",
        "properties": {
            "question": {"type": "string", "maxLength": 300, "description": "The question, in the person's language"},
            "kind": {"type": "string", "enum": list(QUESTION_KINDS)},
            "record_kind": {"type": "string", "enum": RECORD_KINDS},
            "record_ids": {"type": "array", "maxItems": QUESTION_OPTIONS, "items": {"type": "integer"}},
            "options": {"type": "array", "maxItems": QUESTION_OPTIONS, "items": {"type": "string", "maxLength": 60}},
            "value": {"type": "string", "enum": list(VALUE_TYPES)},
            "placeholder": {"type": "string", "maxLength": 60},
        },
        "required": ["question", "kind"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="always",
    shown=SHOWN_QUESTION,
    records=lambda env, arguments, data: question_records(env, data),
)
def ask_question(env, arguments):
    kind = arguments["kind"]
    offered = offered_records(env, arguments) if kind in (QUESTION_RECORDS, QUESTION_YES_NO) else []
    if kind == QUESTION_RECORDS and not offered:
        raise OperationRefused(env._("A choice of records needs the records, by record_kind and record_ids."))
    if kind == QUESTION_YES_NO and len(offered) > 1:
        raise OperationRefused(env._("A yes or no question is about one record at most."))
    options = [option.strip() for option in arguments.get("options") or () if option.strip()]
    if kind == QUESTION_VALUES and len(options) < 2:
        raise OperationRefused(env._("A choice of values needs two to five options."))
    return asked(
        question(
            kind,
            arguments["question"].strip(),
            records=offered,
            options=options if kind == QUESTION_VALUES else (),
            value=arguments.get("value") or VALUE_TEXT,
            placeholder=(arguments.get("placeholder") or "").strip(),
        )
    )


def offered_records(env, arguments):
    """The records a question offers, in the order given; refused when one is not a record the person may read."""
    ids = list(dict.fromkeys(arguments.get("record_ids") or ()))
    if not ids:
        return []
    model = LOOKUP_KINDS.get(arguments.get("record_kind"), (None,))[0]
    if model not in env:
        raise OperationRefused(env._("Give the record_kind of the records the question offers."))
    found = env[model].search([("id", "in", ids)])
    if len(found) != len(ids):
        raise OperationRefused(env._("Offer only records taken from answers, which the person may read."))
    return [found.browse(record_id) for record_id in ids]
