"""The registry of the operations through which the assistant reaches MediLab. Each is declared with
assistant_operation() in a file of the operations folder, and each file is loaded on its own, so one that does not
load switches off only its own operations."""

import functools
import importlib
import logging
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from odoo.api import Environment
from odoo.exceptions import AccessError

from odoo.addons.sol_assistant.constants.assistant import MODE_READ_ONLY
from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS, LEFT_OUT_MODULES
from odoo.addons.sol_assistant.constants.operations import (
    OPERATION_NAME_PATTERN,
    SHOWN,
    SHOWN_STEP,
    TIER_READ,
    TIERS,
)
from odoo.addons.sol_assistant.services.bedrock_client import tool_name
from odoo.addons.sol_assistant.services.guide.index import categories
from odoo.addons.sol_assistant.services.records import records_in

Handler = Callable[[Environment, dict], Any]
Tier = str | Callable[[Environment, dict], str]
Availability = Callable[[Environment], bool]
Records = Callable[[Environment, dict, Any], list]
Confirmation = Callable[[Environment, dict, Any], str | dict]

NAME = re.compile(OPERATION_NAME_PATTERN)
INTEGER_TEXT = re.compile(r"-?\d+")
BOOLEAN_TEXT = {"true": True, "false": False}
PACKAGE = "odoo.addons.sol_assistant."

_logger = logging.getLogger(__name__)
JSON_TYPES = {
    "string": str,
    "integer": int,
    "boolean": bool,
    "object": dict,
    "array": list,
}


class OperationRefused(Exception):
    """An operation that cannot run with these arguments, such as a record the person may not read; the message is
    given to the model and is in the person's language. `ask` is the question that settles it, such as a choice the
    person makes, which MediLab asks them itself."""

    def __init__(self, message, ask=None):
        super().__init__(message)
        self.ask = ask


@dataclass(frozen=True)
class AssistantOperation:
    """An operation as its module declares it."""

    name: str
    description: str
    input_schema: dict
    tier: Tier
    handler: Handler
    summary: Handler | None
    shown: str
    label: Any
    done_label: Any
    available: Availability | None
    records: Records | None
    confirmation: Confirmation | None
    category: str

    @property
    def changes(self) -> bool:
        """Whether the operation may change something: a tier that depends on the arguments is never only a read."""
        return self.tier != TIER_READ

    def available_in(self, env: Environment) -> bool:
        """Whether the operation exists in the person's database, such as one of E-commerce while it is installed."""
        return self.available is None or self.available(env)

    def label_in(self, env: Environment) -> str:
        """What a step of the operation does, in the person's language; its name when it has no label."""
        return env._(self.label) if self.label else self.name

    def done_label_in(self, env: Environment) -> str:
        """What a finished step of the operation did, in the person's language."""
        return env._(self.done_label) if self.done_label else self.label_in(env)

    def labels_in(self, env: Environment) -> tuple[str, str]:
        """What a step of the operation does while it runs and once it is done."""
        return self.label_in(env), self.done_label_in(env)

    def tier_for(self, env: Environment, arguments: dict) -> str:
        tier = self.tier(env, arguments) if callable(self.tier) else self.tier
        if tier not in TIERS:
            raise ValueError(f"Operation {self.name} named the unknown tier {tier!r}.")
        return tier

    def records_of(self, env: Environment, arguments: dict, data: Any) -> list:
        """The records an answer is about, as recordsets: those the operation names and those its data gives as an
        object with a model and an id."""
        named = self.records(env, arguments, data) if self.records else []
        return [*named, *records_in(env, data)]

    def run(self, env: Environment, arguments: dict) -> Any:
        """The handler's answer, in the person's environment; full rights are refused."""
        if env.su:
            raise AccessError(env._("The assistant never runs an operation with full rights."))
        check_arguments(env, self.input_schema, arguments)
        return self.handler(env, arguments)


_OPERATIONS: dict[str, AssistantOperation] = {}
# The file each operation is declared in, and the files switched off with the reason, by their path in the module.
_FILES: dict[str, str] = {}
_SKIPPED: dict[str, str] = {}


def file_of(module_name: str) -> str:
    """A Python module's path in the assistant's module, such as operations/tasks.py."""
    return module_name.removeprefix(PACKAGE).replace(".", "/") + ".py"


def load_file(module_name: str) -> bool:
    """Import one operations file. When it does not import, or one of its declarations is wrong, such as a name
    declared twice, the operations it declared are taken out again, it is kept as switched off with the reason, and
    the failure is logged; the assistant's module still loads. Whether it loaded."""
    before = set(_OPERATIONS)
    try:
        importlib.import_module(module_name)
    except Exception as error:
        for name in set(_OPERATIONS) - before:
            declaring = _OPERATIONS.pop(name).handler.__module__
            # Another operations file it imported is imported again on its own turn, and declares its own again.
            if declaring.startswith(f"{PACKAGE}operations."):
                sys.modules.pop(declaring, None)
        declared_operations.cache_clear()
        reason = _SKIPPED[file_of(module_name)] = f"{type(error).__name__}: {error}"
        _logger.error("The assistant's operations of %s are switched off: %s", file_of(module_name), reason)
        return False
    for name in set(_OPERATIONS) - before:
        declaring = _OPERATIONS[name].handler.__module__
        _FILES[name] = file_of(declaring if declaring.startswith(f"{PACKAGE}operations.") else module_name)
    return True


def operation_files() -> Mapping[str, str]:
    """The file each loaded operation is declared in, by the operation's name."""
    return MappingProxyType(dict(sorted(_FILES.items())))


def skipped_files() -> Mapping[str, str]:
    """The operations files switched off because they did not load, with the reason, by their path."""
    return MappingProxyType(dict(sorted(_SKIPPED.items())))


def assistant_operation(
    name: str,
    description: str,
    input_schema: dict,
    tier: Tier,
    category: str | None = None,
    summary: Handler | None = None,
    shown: str = SHOWN_STEP,
    label: Any = None,
    done_label: Any = None,
    available: Availability | None = None,
    records: Records | None = None,
    confirmation: Confirmation | None = None,
) -> Callable[[Handler], Handler]:
    """Declare the decorated function as the handler of an operation. `category` is the area of the guide it belongs
    to, which a turn is given its operations with, or always for those every turn is given. `shown` says how the panel shows its calls, and
    `label` and `done_label`, lazy translations, what a step of it does in words while it runs and once it is done;
    `available` says whether it exists in a database, such as installed(), and leaves it out of the others; `records`
    gives, from the arguments and the answer, the records the answer is about, which the panel shows as chips;
    `confirmation`, for an operation that changes something, the sentence that says it was done, worded from the
    arguments and the result in the person's language, as text or as `parts.confirmations.sentence()` gives it with
    the records it names."""
    if not NAME.fullmatch(name):
        raise ValueError(f"Operation name {name!r} is not <document type>.<verb>.")
    if not (callable(tier) or tier in TIERS):
        raise ValueError(f"Operation {name} has no tier.")
    if category is None:
        raise ValueError(f"Operation {name} has no category.")
    if category != CATEGORY_ALWAYS and category not in categories():
        raise ValueError(f"Operation {name} has the category {category!r}, which the guide's index does not describe.")
    if tier != TIER_READ and summary is None:
        raise ValueError(f"Operation {name} changes something and has no summary.")
    if tier != TIER_READ and confirmation is None:
        raise ValueError(f"Operation {name} changes something and has no confirmation.")
    if input_schema.get("type") != "object":
        raise ValueError(f"Operation {name} takes an object of arguments.")
    if bool(label) != bool(done_label):
        raise ValueError(f"Operation {name} has a label without the label of its finished step, or the other way.")
    if shown not in SHOWN:
        raise ValueError(f"Operation {name} is shown as the unknown {shown!r}.")

    def register(handler: Handler) -> Handler:
        known = _OPERATIONS.get(name)
        if known and (known.handler.__module__, known.handler.__qualname__) != (
            handler.__module__,
            handler.__qualname__,
        ):
            raise ValueError(f"Operation {name} is declared twice.")
        _OPERATIONS[name] = AssistantOperation(
            name,
            description,
            input_schema,
            tier,
            handler,
            summary,
            shown,
            label,
            done_label,
            available,
            records,
            confirmation,
            category,
        )
        declared_operations.cache_clear()
        return handler

    return register


def installed(module: str) -> Availability:
    """The availability of an operation of a module that may not be installed: only in the databases where it is, and
    never for a module the assistant leaves out."""
    return lambda env: module not in LEFT_OUT_MODULES and module in env.registry._init_modules


@functools.cache
def declared_operations() -> Mapping[str, AssistantOperation]:
    """Every declared operation, by name, sorted; built once after the last declaration."""
    return MappingProxyType(dict(sorted(_OPERATIONS.items())))


def declared_name(name: str) -> str:
    """The operation a call names, also when the model wrote a tool's name of an operation it was not given, such as
    order_list for order.list."""
    return {tool_name(declared): declared for declared in declared_operations()}.get(name, name)


def offered_operations(env: Environment, mode: str, chosen: Any = None) -> dict[str, AssistantOperation]:
    """The operations the model is given in a mode, of those that exist in the person's database: in Read only, only
    those that read whatever their arguments; with `chosen` categories, only theirs and those of always. This is the
    only place the mode chooses operations."""
    return {
        name: operation
        for name, operation in declared_operations().items()
        if operation.available_in(env)
        and (mode != MODE_READ_ONLY or not operation.changes)
        and (chosen is None or operation.category in chosen or operation.category == CATEGORY_ALWAYS)
    }


def coerced(expected: dict, value: Any) -> Any:
    """The value as the type its schema wants, where only one reading is possible: digits as an integer, true or
    false as a boolean, a number as a string and a single value as a list of it; otherwise the value as it is."""
    kind = expected.get("type")
    if kind == "integer" and isinstance(value, str) and INTEGER_TEXT.fullmatch(value.strip()):
        return int(value)
    if kind == "boolean" and isinstance(value, str) and value.strip().lower() in BOOLEAN_TEXT:
        return BOOLEAN_TEXT[value.strip().lower()]
    if kind == "string" and isinstance(value, int | float) and not isinstance(value, bool):
        return str(value)
    if kind == "array" and value is not None:
        items = expected.get("items", {})
        return [coerced(items, item) for item in (value if isinstance(value, list) else [value])]
    return value


def check_arguments(env: Environment, schema: dict, arguments: Any) -> None:
    """Refuse arguments that do not match an operation's schema: its required properties, their types and choices,
    no property it does not name, and no record id below 1. A value is first taken as the type its schema wants
    where only one reading is possible, such as "4" as 4, in the arguments themselves."""
    if not isinstance(arguments, dict):
        raise OperationRefused(env._("The arguments must be an object."))
    properties = schema.get("properties", {})
    missing = [name for name in schema.get("required", ()) if name not in arguments]
    if missing:
        raise OperationRefused(env._("Missing arguments: %s.", ", ".join(missing)))
    unknown = [name for name in arguments if name not in properties]
    if unknown:
        raise OperationRefused(env._("Unknown arguments: %s.", ", ".join(unknown)))
    for name, value in list(arguments.items()):
        expected = properties[name]
        value = arguments[name] = coerced(expected, value)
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
        # A record's id is never 0 or less: such a value would read as no record, such as the person themselves.
        if kind is int and name.endswith("_id") and value < 1:
            raise OperationRefused(
                env._("The argument %(name)s is not a record's id: find the record first, or leave it out.", name=name)
            )


def find_readable(env: Environment, model: str, record_id: int):
    """The record of the model with that id, read as the person; one they may not read is not found."""
    record = env[model].search([("id", "=", record_id)], limit=1)
    if not record:
        raise OperationRefused(
            env._(
                "No record of this type has the id %(id)s among those you may read. An id names a record of one "
                "document type only: use an id an answer gave for this type, or read the record the id came from. "
                "Never ask the person for an id.",
                id=record_id,
            )
        )
    return record
