"""How the assistant finds a record by the name or code the person wrote."""

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CUSTOMER,
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
)

# The kinds of record the person names, by the word the model uses. An assignee is a person or a department the person
# may give a task to; sale.order is E-commerce's quotation, named by its model since the assistant does not depend on
# E-commerce.
LOOKUP_KINDS = {
    "person": (MODEL_PERSON,),
    "assignee": (MODEL_PERSON, MODEL_DEPARTMENT),
    "department": (MODEL_DEPARTMENT,),
    "task": (MODEL_TASK,),
    "sample": (MODEL_SAMPLE,),
    "test_request": (MODEL_TEST_REQUEST,),
    "test_report": (MODEL_TEST_REPORT,),
    "machine": (MODEL_MACHINE,),
    "customer": (MODEL_CUSTOMER,),
    "change_request": (MODEL_CHANGE_REQUEST,),
    "order": ("sale.order",),
}
# How many records of a kind are compared with the text: those whose code or name has a word of it, then the latest.
LOOKUP_POOL = 2000
# The most records suggested.
SUGGESTIONS = 5
# The most records a conversation knows, which a name is matched against before it is looked up.
KNOWN_RECORDS = 200
# The score of a record whose every word of the text is one of its name's words.
WORDS_SCORE = 0.9
# How close a word of the text is to a word of the name to count.
WORD_SCORE = 0.8
# How close the whole text is to the whole name to count, such as a name written without its spaces.
WHOLE_SCORE = 0.9
# A record this close, and closer by LOOKUP_MARGIN than every other, is taken as the one meant.
CLOSE_SCORE = 0.8
LOOKUP_MARGIN = 0.1
# The least score of a suggested record: one word of a name of four alike.
SUGGEST_SCORE = 0.25
# What the model is told of the question of which record the person means.
FIND_NOTE = (
    "MediLab asked the person which record they mean, with these choices, which ended the turn. Their next message "
    "answers it: a choice names its record. When they answer No or None of these, ask them with question_ask, kind "
    "value, who or which one they mean, and never look up the same words again."
)
# The letters a code typed by hand mistakes for digits.
CODE_LOOKALIKES = str.maketrans({"O": "0", "L": "1", "I": "1"})
