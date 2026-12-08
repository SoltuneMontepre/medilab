"""The replay cases: read from cases/*.yaml, one file per area, and checked before anything runs. Plain Python, so the
dry run needs neither Odoo nor a database."""

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CASES_DIR = Path(__file__).parent / "cases"

# The conversation's modes, as the assistant names them.
MODES = ("read_only", "ask_first", "act")
# The furthest a turn went: it only read, asked a question, proposed a change, opened the signing dialog, made a change,
# had a change refused, or ended with an error.
TIERS = ("read", "question", "proposed", "signing", "done", "refused", "error")
QUESTION_KINDS = ("yes_no", "records", "values", "value")
# What a message of a case does: write a text, click a record of the open question, click a button of it, or Do it on
# the latest proposed change of an operation.
MESSAGE_KINDS = ("say", "choose", "click", "do_it")
LOGIN = re.compile(r"demo\.[a-z0-9_]+")

LISTS = ("calls", "not_calls", "names", "not_names", "forbid", "says_any", "forbid_patterns")
COUNTS = ("actions", "questions", "max_questions", "records_shown")
EXPECTATIONS = (*LISTS, *COUNTS, "tier", "question", "changed")


class CaseError(ValueError):
    """A case file that cannot be replayed, with where and why."""


@dataclass
class Message:
    kind: str
    value: object
    expect: dict = field(default_factory=dict)


@dataclass
class Case:
    id: str
    area: str
    login: str
    mode: str
    messages: list[Message]
    expect: dict
    requires: list[str]
    source: str = ""

    def required(self):
        """The operations the case needs, each a pattern with alternatives, from `requires` and every expected call."""
        wanted = list(self.requires) + list(self.expect.get("calls", ()))
        for message in self.messages:
            wanted += message.expect.get("calls", ())
        return list(dict.fromkeys(wanted))

    def missing(self, declared):
        """The required patterns no declared operation matches: the case is pending while there is one."""
        return [pattern for pattern in self.required() if not any(matches(pattern, name) for name in declared)]


def matches(pattern, name):
    """Whether an operation's name matches a pattern: a glob, or several separated by |."""
    return any(fnmatch.fnmatchcase(name, alternative.strip()) for alternative in pattern.split("|"))


def _expect(where, values):
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise CaseError(f"{where}: expect is not a mapping.")
    unknown = set(values) - set(EXPECTATIONS)
    if unknown:
        raise CaseError(f"{where}: unknown expectations {sorted(unknown)}.")
    for key in LISTS:
        if key in values and not (
            isinstance(values[key], list) and all(isinstance(item, str) and item for item in values[key])
        ):
            raise CaseError(f"{where}: {key} is not a list of texts.")
    for pattern in values.get("forbid_patterns", ()):
        try:
            re.compile(pattern)
        except re.error as error:
            raise CaseError(f"{where}: forbid_patterns {pattern!r}: {error}.") from error
    for key in COUNTS:
        if key in values and not (isinstance(values[key], int) and values[key] >= 0):
            raise CaseError(f"{where}: {key} is not a count.")
    tiers = values.get("tier")
    if tiers is not None and not all(tier in TIERS for tier in ([tiers] if isinstance(tiers, str) else tiers)):
        raise CaseError(f"{where}: tier {tiers!r} is not one of {TIERS}.")
    if "question" in values and values["question"] not in QUESTION_KINDS:
        raise CaseError(f"{where}: question {values['question']!r} is not one of {QUESTION_KINDS}.")
    if "changed" in values and not isinstance(values["changed"], bool):
        raise CaseError(f"{where}: changed is not true or false.")
    return dict(values)


def _message(where, index, values):
    if not isinstance(values, dict):
        raise CaseError(f"{where}: message {index} is not a mapping.")
    kinds = [kind for kind in MESSAGE_KINDS if kind in values]
    if len(kinds) != 1 or set(values) - {*MESSAGE_KINDS, "expect"}:
        raise CaseError(f"{where}: message {index} needs exactly one of {MESSAGE_KINDS}, and expect.")
    kind = kinds[0]
    value = values[kind]
    if index == 1 and kind != "say":
        raise CaseError(f"{where}: the first message must be said.")
    if kind in ("say", "click", "do_it") and not (isinstance(value, str) and value.strip()):
        raise CaseError(f"{where}: message {index} {kind} needs a text.")
    if kind == "choose" and not ((isinstance(value, str) and value.strip()) or (isinstance(value, int) and value > 0)):
        raise CaseError(f"{where}: message {index} choose needs a name or a place from 1.")
    return Message(kind, value, _expect(f"{where} message {index}", values.get("expect")))


def _case(path, area, values):
    if not isinstance(values, dict) or not isinstance(values.get("id"), str):
        raise CaseError(f"{path.name}: a case has no id.")
    where = f"{path.name} {values['id']}"
    unknown = set(values) - {"id", "as", "mode", "messages", "expect", "requires", "source"}
    if unknown:
        raise CaseError(f"{where}: unknown keys {sorted(unknown)}.")
    login = values.get("as")
    if not (isinstance(login, str) and LOGIN.fullmatch(login)):
        raise CaseError(f"{where}: as must be a demo login such as demo.tester.")
    if values.get("mode") not in MODES:
        raise CaseError(f"{where}: mode must be one of {MODES}.")
    messages = values.get("messages")
    if not isinstance(messages, list) or not messages:
        raise CaseError(f"{where}: messages is empty.")
    requires = values.get("requires", [])
    if not (isinstance(requires, list) and all(isinstance(item, str) for item in requires)):
        raise CaseError(f"{where}: requires is not a list of operation patterns.")
    return Case(
        id=values["id"],
        area=area,
        login=login,
        mode=values["mode"],
        messages=[_message(where, index, message) for index, message in enumerate(messages, start=1)],
        expect=_expect(where, values.get("expect")),
        requires=requires,
        source=values.get("source", ""),
    )


def load(directory=CASES_DIR, case_id=None, area=None):
    """Every case of the files, checked, or those of one area or the one case asked for."""
    found, seen = [], set()
    for path in sorted(Path(directory).glob("*.yaml")):
        content = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(content.get("area"), str) or not isinstance(content.get("cases"), list):
            raise CaseError(f"{path.name}: needs an area and a list of cases.")
        for values in content["cases"]:
            case = _case(path, content["area"], values)
            if case.id in seen:
                raise CaseError(f"{path.name}: case {case.id} is there twice.")
            seen.add(case.id)
            found.append(case)
    if case_id:
        found = [case for case in found if case.id == case_id]
        if not found:
            raise CaseError(f"There is no case {case_id}.")
    if area:
        found = [case for case in found if case.area == area]
        if not found:
            raise CaseError(f"There is no area {area}.")
    return found
