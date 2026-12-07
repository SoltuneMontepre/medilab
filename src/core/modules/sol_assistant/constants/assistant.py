"""Modes, roles and states of the assistant, the limits of a turn and the Bedrock call."""

# The person's choice of how far the assistant goes.
MODE_READ_ONLY = "read_only"
MODE_ASK_FIRST = "ask_first"
MODE_ACT = "act"
# The modes the assistant works in so far; the others are shown and refused.
WORKING_MODES = (MODE_READ_ONLY,)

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
# The longest a single call to Bedrock waits.
CALL_SECONDS = 60
# How long connecting to Bedrock may take.
CONNECT_SECONDS = 10
# The longest answer the model writes in one call.
MAX_OUTPUT_TOKENS = 4096
# How many characters of the first message make a new conversation's title.
TITLE_LENGTH = 60
# The longest message a person sends.
MESSAGE_LENGTH = 4000

# The image types a person adds to a message, by their MIME type, with the format Bedrock names them by.
IMAGE_FORMATS = {"image/png": "png", "image/jpeg": "jpeg", "image/gif": "gif", "image/webp": "webp"}
# How many images one message holds, and the largest image Bedrock reads.
IMAGES_PER_MESSAGE = 4
IMAGE_BYTES = 3_750_000
# How many of the conversation's latest images the model is given; older ones are named, not sent again.
IMAGES_PER_TURN = 8

# The environment variables holding the Bedrock API key and the region the calls go to.
API_KEY_VARIABLE = "BEDROCK_API_KEY"
REGION_VARIABLE = "BEDROCK_REGION"
