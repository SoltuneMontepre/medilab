"""The scopes of the assistant's daily limits, and the states, decisions and events of a request for more."""

SCOPE_PERSON = "person"
SCOPE_LABORATORY = "laboratory"
# The share of a person's limit from which the panel offers to ask for more.
NEAR_SHARE = 90

REQUEST_REQUESTED = "requested"
REQUEST_GRANTED = "granted"
REQUEST_DECLINED = "declined"
DECISION_RESET = "reset"
DECISION_OWN_LIMIT = "own_limit"

EVENT_LIMIT_REQUESTED = "assistant_limit.requested"
EVENT_LIMIT_DECIDED = "assistant_limit.decided"
