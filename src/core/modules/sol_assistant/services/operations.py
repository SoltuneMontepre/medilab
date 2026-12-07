"""The registry of the operations through which the assistant reaches MediLab. Each is declared with
assistant_operation() in a file of the operations folder."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from odoo.api import Environment
from odoo.exceptions import AccessError

from odoo.addons.sol_assistant.constants.operations import OPERATION_NAME_PATTERN, TIER_READ, TIERS

Handler = Callable[[Environment, dict], Any]
Tier = str | Callable[[Environment, dict], str]

NAME = re.compile(OPERATION_NAME_PATTERN)
JSON_TYPES = {
    "string": str,
    "integer": int,
    "boolean": bool,
    "object": dict,
    "array": list,
}


class OperationRefused(Exception):
    """An operation that cannot run with these arguments, such as a record the person may not read; the message is
    given to the model and is in the person's language."""


@dataclass(frozen=True)
class AssistantOperation:
    """An operation as its module declares it."""

    name: str
    description: str
    input_schema: dict
    tier: Tier
    handler: Handler
    summary: Handler | None

    @property
    def changes(self) -> bool:
        """Whether the operation may change something: a tier that depends on the arguments is never only a read."""
        return self.tier != TIER_READ

    def tier_for(self, env: Environment, arguments: dict) -> str:
        tier = self.tier(env, arguments) if callable(self.tier) else self.tier
        if tier not in TIERS:
            raise ValueError(f"Operation {self.name} named the unknown tier {tier!r}.")
        return tier

    def run(self, env: Environment, arguments: dict) -> Any:
        """The handler's answer, in the person's environment; full rights are refused."""
        if env.su:
            raise AccessError(env._("The assistant never runs an operation with full rights."))
        check_arguments(env, self.input_schema, arguments)
        return self.handler(env, arguments)


_OPERATIONS: dict[str, AssistantOperation] = {}


def assistant_operation(
    name: str, description: str, input_schema: dict, tier: Tier, summary: Handler | None = None
) -> Callable[[Handler], Handler]:
    """Declare the decorated function as the handler of an operation."""
    if not NAME.fullmatch(name):
        raise ValueError(f"Operation name {name!r} is not <document type>.<verb>.")
    if not (callable(tier) or tier in TIERS):
        raise ValueError(f"Operation {name} has no tier.")
    if tier != TIER_READ and summary is None:
        raise ValueError(f"Operation {name} changes something and has no summary.")
    if input_schema.get("type") != "object":
        raise ValueError(f"Operation {name} takes an object of arguments.")

    def register(handler: Handler) -> Handler:
        known = _OPERATIONS.get(name)
        if known and (known.handler.__module__, known.handler.__qualname__) != (
            handler.__module__,
            handler.__qualname__,
        ):
            raise ValueError(f"Operation {name} is declared twice.")
        _OPERATIONS[name] = AssistantOperation(name, description, input_schema, tier, handler, summary)
        return handler

    return register


def declared_operations() -> dict[str, AssistantOperation]:
    """Every declared operation, by name."""
    return dict(sorted(_OPERATIONS.items()))


def check_arguments(env: Environment, schema: dict, arguments: Any) -> None:
    """Refuse arguments that do not match an operation's schema: its required properties, their types and choices,
    and no property it does not name."""
    if not isinstance(arguments, dict):
        raise OperationRefused(env._("The arguments must be an object."))
    properties = schema.get("properties", {})
    missing = [name for name in schema.get("required", ()) if name not in arguments]
    if missing:
        raise OperationRefused(env._("Missing arguments: %s.", ", ".join(missing)))
    unknown = [name for name in arguments if name not in properties]
    if unknown:
        raise OperationRefused(env._("Unknown arguments: %s.", ", ".join(unknown)))
    for name, value in arguments.items():
        expected = properties[name]
        kind = JSON_TYPES.get(expected.get("type", ""), object)
        # A boolean is an int in Python, so it is told apart from an integer.
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise OperationRefused(env._("The argument %(name)s must be a %(type)s.", name=name, type=expected["type"]))
        if "enum" in expected and value not in expected["enum"]:
            raise OperationRefused(
                env._("The argument %(name)s must be one of %(values)s.", name=name, values=", ".join(expected["enum"]))
            )
        if kind is int and value < expected.get("minimum", value):
            raise OperationRefused(env._("The argument %(name)s is too small.", name=name))


def find_readable(env: Environment, model: str, record_id: int):
    """The record of the model with that id, read as the person; one they may not read is not found."""
    record = env[model].search([("id", "=", record_id)], limit=1)
    if not record:
        raise OperationRefused(env._("No record %(id)s was found among those you may read.", id=record_id))
    return record
