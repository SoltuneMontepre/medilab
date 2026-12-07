"""Asks Claude to refine the parameters the rules suggest for the rows of a list of accredited tests."""

import json
from dataclasses import dataclass

import requests

from odoo.addons.sol_onboarding.constants.onboarding import (
    AI_BETA,
    AI_MAX_TOKENS,
    AI_MODEL,
    AI_TIMEOUT_SECONDS,
    AI_URL,
    AI_VERSION,
)
from odoo.addons.sol_onboarding.services.parameter_rules import ParameterName
from odoo.addons.sol_onboarding.services.parsing import clean_text

SYSTEM_PROMPT = (
    "You name the test parameters of rows from a Vietnamese laboratory's list of accredited tests. "
    "For each row, give the analytes or properties it measures, one parameter each, with an English and a Vietnamese "
    "name. Split a row that names several analytes. Use a name from the catalog when one means the same. "
    "Keep the rules' suggestion when it is right. Answer only with the rows you were given, by their key. "
    "Give a reason of one short sentence for each row."
)

PARAMETER_SCHEMA = {
    "type": "object",
    "properties": {"name_en": {"type": "string"}, "name_vi": {"type": "string"}},
    "required": ["name_en", "name_vi"],
    "additionalProperties": False,
}
ROWS_SCHEMA = {
    "type": "object",
    "properties": {
        "rows": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "parameters": {"type": "array", "items": PARAMETER_SCHEMA},
                    "reason": {"type": "string"},
                },
                "required": ["key", "parameters", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["rows"],
    "additionalProperties": False,
}


# The longest reason kept for a row.
REASON_LENGTH = 200


@dataclass(frozen=True)
class AiAnswer:
    parameters: list[ParameterName]
    reason: str


class AiUnavailable(Exception):
    """The AI gave no usable answer; the message says why in a few words and never holds the key."""


def refine_parameters(
    api_key: str, rows: list[dict], catalog: list[str], timeout: float = AI_TIMEOUT_SECONDS
) -> dict[str, AiAnswer]:
    """The parameters Claude names for each row and why, by its key. A row is {"key", "test_vi", "test_en", "limit", "rules"},
    its rules the {"name_en", "name_vi"} they suggest; the catalog is the English names of the test parameters that
    exist. Connecting and waiting for the answer take at most timeout seconds each. Raises AiUnavailable on any
    failure."""
    body = {
        "model": AI_MODEL,
        "max_tokens": AI_MAX_TOKENS,
        "fallbacks": "default",
        "system": SYSTEM_PROMPT,
        "messages": [
            {"role": "user", "content": json.dumps({"catalog": catalog, "rows": rows}, ensure_ascii=False)},
        ],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": ROWS_SCHEMA}},
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": AI_VERSION,
        "anthropic-beta": AI_BETA,
        "content-type": "application/json",
    }
    try:
        response = requests.post(AI_URL, headers=headers, json=body, timeout=timeout)
    except (requests.RequestException, UnicodeError) as error:
        # A request error can carry the headers, so only its class is kept.
        raise AiUnavailable(type(error).__name__) from None
    if response.status_code != 200:
        raise AiUnavailable(f"HTTP {response.status_code}")
    try:
        message = response.json()
        if message.get("stop_reason") == "refusal":
            raise AiUnavailable("refused")
        text = next(block["text"] for block in message["content"] if block.get("type") == "text")
        return _parameters(json.loads(text)["rows"])
    except (KeyError, TypeError, AttributeError, ValueError, StopIteration):
        raise AiUnavailable("unreadable answer") from None


def _parameters(rows: list) -> dict[str, AiAnswer]:
    """The names and reasons of the rows an answer holds; a name missing in one language is the other's, and none is
    dropped."""
    result = {}
    for row in rows:
        names = []
        for parameter in row["parameters"]:
            name_en, name_vi = clean_text(parameter["name_en"]), clean_text(parameter["name_vi"])
            if name_en or name_vi:
                names.append(ParameterName(name_en or name_vi, name_vi or name_en))
        result[row["key"]] = AiAnswer(names, clean_text(row.get("reason", ""))[:REASON_LENGTH])
    return result
