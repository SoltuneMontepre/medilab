"""The tiers of the assistant's operations and the rules every operation keeps."""

# An operation that reads, checks or simulates and writes nothing.
TIER_READ = "read"
# A change to the person's own work.
TIER_WRITE = "write"
# A change that affects someone else.
TIER_CONFIRM = "confirm"
# Signing, approving a document with an approval chain, or sending one for approval.
TIER_SIGN = "sign"
TIERS = (TIER_READ, TIER_WRITE, TIER_CONFIRM, TIER_SIGN)

# An operation's name: its document type and its verb, such as task.assign.
OPERATION_NAME_PATTERN = r"[a-z][a-z_]*\.[a-z][a-z_]*"
# How many records an operation that lists returns at most; it also returns the count of all of them.
LIST_LIMIT = 50
# The methods that record a signature, which only the person calls from the document's signing dialog.
SIGNING_METHODS = frozenset({"action_sign", "action_request_sign", "_approval_sign", "_approval_record"})

# How the panel shows a call of an operation: as a step the assistant runs, as its plan's checklist, or only as the
# question it asks.
SHOWN_STEP = "step"
SHOWN_PLAN = "plan"
SHOWN_QUESTION = "question"
SHOWN = (SHOWN_STEP, SHOWN_PLAN, SHOWN_QUESTION)
