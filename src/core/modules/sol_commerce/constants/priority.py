"""The impact of a priority request on the laboratory's work, how it was decided and the Head of Laboratory's review."""

from odoo.addons.sol_laboratory.constants.feasibility import IMPACT_INFEASIBLE, IMPACT_NONE, IMPACT_RISK, IMPACT_SAFE

# What Sales sees of the impact: a category, never the work it moves.
IMPACT_SELECTION = [
    (IMPACT_NONE, "Fits the schedule"),
    (IMPACT_SAFE, "Moves other work"),
    (IMPACT_RISK, "Affects other customers"),
    (IMPACT_INFEASIBLE, "Cannot be met"),
]
# The impacts the Head of Laboratory reviews before Sales decides.
REVIEWED_IMPACTS = (IMPACT_SAFE, IMPACT_RISK, IMPACT_INFEASIBLE)

PATH_DIRECT = "direct"
PATH_REVIEW = "lab_head_review"
PATH_SELECTION = [(PATH_DIRECT, "Direct"), (PATH_REVIEW, "Head of Laboratory review")]

REVIEW_PENDING = "pending"
REVIEW_APPROVED = "approved"
REVIEW_REFUSED = "refused"
REVIEW_CANCELLED = "cancelled"
REVIEW_SELECTION = [
    (REVIEW_PENDING, "Waiting for review"),
    (REVIEW_APPROVED, "Approved"),
    (REVIEW_REFUSED, "Refused"),
    (REVIEW_CANCELLED, "Cancelled"),
]

REVIEW_TRIGGER = "priority_review_requested"
REVIEW_ACTION = "review_priority"

# What a row of a review says happens to a test, as the laboratory's simulation names it.
MOVE_SELECTION = [
    ("incoming", "New"),
    ("shifted", "Moved, still in time"),
    ("at_risk", "Moved past its due date"),
    ("commitment", "Scheduled booking moved"),
]
