"""The questions the assistant asks the person, each with its answers."""

# The kinds of question: yes or no; a choice among records; a choice among values; a value the person writes.
QUESTION_YES_NO = "yes_no"
QUESTION_RECORDS = "records"
QUESTION_VALUES = "values"
QUESTION_VALUE = "value"
QUESTION_KINDS = (QUESTION_YES_NO, QUESTION_RECORDS, QUESTION_VALUES, QUESTION_VALUE)
# What a value the person writes is: any text, or a date, which the panel offers quick picks for.
VALUE_TEXT = "text"
VALUE_DATE = "date"
VALUE_TYPES = (VALUE_TEXT, VALUE_DATE)
# The most records or values a question offers.
QUESTION_OPTIONS = 5
# What the model is told of a question asked: the turn ends with it.
ASKED_NOTE = (
    "MediLab showed the person this question with its answers, which ended the turn. Their next message answers it."
)
