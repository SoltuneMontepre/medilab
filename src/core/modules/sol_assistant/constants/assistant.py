"""Modes, roles and states of the assistant, the limits of a turn and the Bedrock call."""

# The person's choice of how far the assistant goes.
MODE_READ_ONLY = "read_only"
MODE_ASK_FIRST = "ask_first"
MODE_ACT = "act"
MODES = (MODE_READ_ONLY, MODE_ASK_FIRST, MODE_ACT)

# An action's state: shown to the person, kept for later, made, refused by MediLab, failed, cancelled, or waiting for
# the person to sign in the document's own signing dialog.
ACTION_PROPOSED = "proposed"
ACTION_WAITING = "waiting"
ACTION_DONE = "done"
ACTION_REFUSED = "refused"
ACTION_FAILED = "failed"
ACTION_CANCELLED = "cancelled"
ACTION_SIGNING = "signing"
ACTION_SKIPPED = "skipped"
# The states in which the person still decides an action.
ACTION_OPEN_STATES = (ACTION_PROPOSED, ACTION_WAITING)
# The context key holding the action a handler runs for, so what it changes is traced to it.
ACTION_CONTEXT = "assistant_action_id"
# The context key of the conversation a call of the model is made in, so a change works out its summary in it.
CONVERSATION_CONTEXT = "assistant_conversation_id"
# The context key of the signing dialog the assistant's sign card opens: it opens also inside the person's signing
# window, where it asks for no code, only the click.
SIGNING_CONTEXT = "assistant_signing"
# The kind of an action's summary that is a signing step.
SUMMARY_SIGN = "sign"

# Who wrote a message of a conversation.
ROLE_PERSON = "person"
ROLE_ASSISTANT = "assistant"
ROLE_OPERATION = "operation"

# Where an action was asked.
ORIGIN_WEB = "web"
ORIGIN_PHONE = "phone"

# A turn makes at most this many rounds of calls and lasts at most this many seconds.
TURN_ROUNDS = 8
TURN_SECONDS = 90
# How often a turn reads whether the person stopped it.
STOP_READ_SECONDS = 1
# The most changes one round of the model calls, which one plan card shows.
PLAN_LINES = 20
# A turn opens at most this many areas besides those it started with, by tools.more or by calling an operation of one.
AREAS_PER_TURN = 2
# The longest a single call to Bedrock waits.
CALL_SECONDS = 60
# The longest the calls of Understand and of the reviewer wait, each.
UNDERSTAND_SECONDS = 10
REVIEW_SECONDS = 15
# How long the turn waits before it asks Bedrock again, once, after Bedrock was busy or took too long.
RETRY_PAUSE_SECONDS = 2
# How long connecting to Bedrock may take.
CONNECT_SECONDS = 10
# The longest answer the model writes in one call.
MAX_OUTPUT_TOKENS = 4096
# How many characters of the first message make a new conversation's title.
TITLE_LENGTH = 60
# The longest message a person sends.
MESSAGE_LENGTH = 4000
# The most starters a new conversation offers.
STARTERS = 6

# The image types a person adds to a message, by their MIME type, with the format Bedrock names them by.
IMAGE_FORMATS = {"image/png": "png", "image/jpeg": "jpeg", "image/gif": "gif", "image/webp": "webp"}
# How many images one message holds, and the largest image Bedrock reads.
IMAGES_PER_MESSAGE = 4
# The most records a message names, such as the suggestion the person chose.
REFERENCES_PER_MESSAGE = 20
IMAGE_BYTES = 3_750_000
# How many of the conversation's latest images the model is given; older ones are named, not sent again.
IMAGES_PER_TURN = 8
# How many documents one message holds, kept to attach to a record and never given to the model, and the extensions
# it takes: PDF, Word, Excel, PowerPoint, OpenDocument and CSV.
DOCUMENTS_PER_MESSAGE = 5
DOCUMENT_EXTENSIONS = ("pdf", "doc", "docx", "odt", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp")
# The largest upload the server takes when web.max_file_upload_size is not set, as the web client has it.
UPLOAD_BYTES = 128 * 1024 * 1024

# How many of the conversation's latest turns the model is given at most; older ones are left out.
HISTORY_TURNS = 20
# Older turns are left out this many at a time, so the start of the history, which the prompt cache keeps, stays the
# same for several turns.
HISTORY_STEP = 5
# The longest answer of an operation of an earlier turn that the model is given again whole; a longer one is replaced
# by a note to call the operation again.
ANSWER_KEPT_CHARS = 2000
# Bedrock bills a token read from its cache at a tenth of an input token; the daily limits count it the same way.
CACHE_READ_SHARE = 10

# The environment variables holding the Bedrock API key and the region the calls go to.
API_KEY_VARIABLE = "BEDROCK_API_KEY"
REGION_VARIABLE = "BEDROCK_REGION"
