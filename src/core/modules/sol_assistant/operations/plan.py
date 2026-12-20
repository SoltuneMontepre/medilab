"""The assistant's plan of a request of several steps, shown to the person as a checklist; it reads and changes
nothing in MediLab."""

from odoo.addons.sol_assistant.constants.operations import SHOWN_PLAN, TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation

PLAN_UPDATE = "plan.update"
# A step's state in the plan.
PLAN_PENDING = "pending"
PLAN_IN_PROGRESS = "in_progress"
PLAN_COMPLETED = "completed"
PLAN_STATES = (PLAN_PENDING, PLAN_IN_PROGRESS, PLAN_COMPLETED)
# The most steps a plan holds.
PLAN_STEPS = 20

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


@assistant_operation(
    PLAN_UPDATE,
    "Show the person your plan for a request that takes several operations or steps, as a checklist. Call it before "
    "the first step with every step, the first in_progress and the rest pending, then call it again with the whole "
    "list each time a step is completed and the next one starts. When the message asks for several things, each is "
    "a step, in the order the person wrote them. Skip it for a question one operation answers. Each step is a short "
    "phrase in the person's language.",
    {
        "type": "object",
        "properties": {
            "steps": {
                "type": "array",
                "maxItems": PLAN_STEPS,
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "maxLength": 80},
                        "state": {"type": "string", "enum": list(PLAN_STATES)},
                    },
                    "required": ["title", "state"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["steps"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="always",
    shown=SHOWN_PLAN,
)
def update_plan(env, arguments):
    return {"steps": plan_steps(arguments)}


def plan_steps(arguments):
    """The plan's steps as the panel shows them, leaving out any step that is not a title and a known state."""
    steps = arguments.get("steps") if isinstance(arguments, dict) else None
    return [
        {"title": step["title"][:80], "state": step["state"]}
        for step in (steps if isinstance(steps, list) else [])[:PLAN_STEPS]
        if isinstance(step, dict) and isinstance(step.get("title"), str) and step.get("state") in PLAN_STATES
    ]
