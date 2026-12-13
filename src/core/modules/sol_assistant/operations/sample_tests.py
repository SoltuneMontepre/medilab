"""The assistant's reads of sample tests at the bench, answered by the methods of the sample tests list and Medilab
Mobile's sample test route. A sample is named by its lab code, never by its customer or the customer's name for it."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.lookup import LOOKUP_POOL, SUGGEST_SCORE, SUGGESTIONS
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.constants.questions import QUESTION_RECORDS, QUESTION_VALUE, QUESTION_YES_NO
from odoo.addons.sol_assistant.services import lookup
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.questions import asked, question, question_records
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.models.testing.operations_board import PRIORITY_RANK
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime

CATEGORY = "testing-results"
# The sample tests list's filters, as its search view names them.
TEST_LISTS = {
    "mine": Domain("is_mine", "=", True),
    "claimable": Domain("can_claim", "=", True),
    "both": Domain("is_mine", "=", True) | Domain("can_claim", "=", True),
}
OPEN_TESTS = Domain("status", "not in", ("approved", "cancelled"))
# What the model is told of a sample test found by its lab code and parameter.
FOUND_NOTE = (
    "These are the sample tests the person meant. Use their ids for a change; ask with question.ask when a value the "
    "person gave has no clear parameter among them."
)
# What a person looks for tests to do: the tests they may claim, or their own.
PURPOSES = {"claim": "can_claim", "own": "is_mine"}
# A lab code's parts, such as PTN, 26, 11 and 0001.
CODE_PARTS = re.compile(r"[\s\-_./]+")
PUNCTUATION = re.compile(r"[^\w\s]")

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    (MODEL_PERSON, "_current"),
    *((MODEL_MACHINE_BOOKING, name) for name in ("person_id", "sample_test_id", "starts_at", "status")),
    *(
        (MODEL_SAMPLE_TEST, name)
        for name in ("_mobile_detail", "_reported_result", "priority", "sample_id.code", "status")
    ),
    *(
        (MODEL_TEST_RESULT, name)
        for name in ("_approval_rejection_reason", "_mobile_value", "_mobile_values", "sample_test_id", "status")
    ),
]


def me(env):
    return env[MODEL_PERSON]._current()


def test_of(env, test_id):
    return find_readable(env, MODEL_SAMPLE_TEST, test_id)


def local_utc(env, text, what):
    """A time written as YYYY-MM-DD HH:MM in the person's time zone, in UTC as Odoo stores it."""
    try:
        local = datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError as error:
        raise OperationRefused(env._("%s must be written as YYYY-MM-DD HH:MM.", what)) from error
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return local.replace(tzinfo=zone).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def own_booking(env, test, status):
    """The person's booking of the test in that status, as they read it."""
    return env[MODEL_MACHINE_BOOKING].search(
        [("sample_test_id", "=", test.id), ("status", "=", status), ("person_id", "=", me(env).id)],
        order="starts_at",
        limit=1,
    )


def result_brief(result):
    """The reported result of a test, as a list shows it; None without one."""
    if not result:
        return None
    statuses = dict(result._fields["status"]._description_selection(result.env))
    return {
        "id": result.id,
        "value": result._mobile_value(),
        "status": statuses.get(result.status or "", ""),
        "rejection_reason": result._approval_rejection_reason() or "",
    }


def test_row(test):
    """A sample test as the worklist shows it: the phone's detail of the test with its priority and whose it is."""
    detail = test._mobile_detail()
    reported = test._reported_result()
    return {
        **{name: detail[name] for name in ("id", "code", "parameter", "way", "due_date", "status", "unit")},
        "priority": dict(test._fields["priority"]._description_selection(test.env)).get(test.priority or "", ""),
        "at_risk": test.at_risk,
        "storage_location": test.storage_location or "",
        "mine": test.is_mine,
        "can_claim": test.can_claim,
        "can_enter_result": detail["can_enter_result"],
        "result": result_brief(reported),
    }


def most_pressing(tests):
    """Urgent first, then at risk, then by due date, as the operations board orders them."""
    return tests.sorted(
        lambda test: (
            PRIORITY_RANK[test.priority or "normal"],
            not test.at_risk,
            test.due_date or datetime.max,
            test.id,
        )
    )


def test_detail(test):
    """One sample test with its method's steps, its bookings and its results so far."""
    env = test.env
    detail = test._mobile_detail()
    bookings = env[MODEL_MACHINE_BOOKING].search([("sample_test_id", "=", test.id)], order="starts_at, id")
    booking_statuses = dict(bookings._fields["status"]._description_selection(env))
    results = env[MODEL_TEST_RESULT].search([("sample_test_id", "=", test.id)])
    return {
        **detail,
        "priority": dict(test._fields["priority"]._description_selection(env)).get(test.priority or "", ""),
        "at_risk": test.at_risk,
        "storage_location": test.storage_location or "",
        "mine": test.is_mine,
        "can_claim": test.can_claim,
        "can_start": bool(own_booking(env, test, "scheduled")),
        "can_finish": bool(own_booking(env, test, "in_progress")),
        "steps": [
            {
                "step": step.sequence,
                "minutes": step.duration_minutes,
                "instruction": step.instruction or "",
                "note": step.note or "",
                "location": step.location_id.display_name or "",
            }
            for step in test.method_step_ids.sorted("sequence")
        ],
        # The bookings the person reads; their machines are named as the board names them.
        "bookings": [
            {
                "id": booking.id,
                "machine": booking.sudo().machine_id.display_name or "",
                "person": booking.sudo().person_id.name or "",
                "start": api_datetime(booking.starts_at),
                "end": api_datetime(booking.ends_at),
                "status": booking_statuses.get(booking.status, ""),
                "missed": booking.is_missed,
                "estimated_end": api_datetime(booking.estimated_end),
            }
            for booking in bookings
        ],
        "results": results._mobile_values(),
    }


@assistant_operation(
    "sample_test.list",
    "List the person's sample tests, those they can claim, or both, as the sample tests list opens: the open ones, "
    "urgent, then at risk, then soonest due first, each with its sample's lab code, parameter, way of testing, status "
    "and its result so far, a result rejected back to them included. Returns at most 50 with the count of all.",
    {
        "type": "object",
        "properties": {
            "list": {"type": "string", "enum": list(TEST_LISTS), "description": "mine, claimable or both"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many tests to skip, for the next page"},
        },
        "required": ["list"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading your sample tests"),
    done_label=_lt("Read your sample tests"),
    records=lambda env, arguments, data: [listed(env, MODEL_SAMPLE_TEST, data["tests"])],
    category=CATEGORY,
)
def list_sample_tests(env, arguments):
    found = most_pressing(env[MODEL_SAMPLE_TEST].search(TEST_LISTS[arguments["list"]] & OPEN_TESTS))
    offset = arguments.get("offset", 0)
    return {"count": len(found), "tests": [test_row(test) for test in found[offset : offset + LIST_LIMIT]]}


@assistant_operation(
    "sample_test.read",
    "Read one sample test by its id: its sample's lab code, parameter, way of testing, unit, decimals and regulation "
    "limit, the steps of its method, its bookings, its results so far and what the person may do with it now.",
    {
        "type": "object",
        "properties": {"sample_test_id": {"type": "integer"}},
        "required": ["sample_test_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading a sample test"),
    done_label=_lt("Read a sample test"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE_TEST].browse(data["id"])],
    category=CATEGORY,
)
def read_sample_test(env, arguments):
    return test_detail(test_of(env, arguments["sample_test_id"]))


def samples_by_code(env, lab_code):
    """The sample tests the person reads, by their sample, of the samples whose lab code is the one written, or else
    ends with it, such as 0001 for PTN.26.11.0001."""
    written = lookup.code_key(lab_code)
    if not written:
        return {}
    parts = sorted((part for part in CODE_PARTS.split(lab_code.strip()) if part), key=len, reverse=True)
    hint = parts[0] if parts else lab_code
    tests = env[MODEL_SAMPLE_TEST].search(
        Domain("sample_id.code", "ilike", hint) & Domain("status", "!=", "cancelled"), limit=LOOKUP_POOL
    )
    by_sample = {}
    for test in tests:
        by_sample.setdefault(test.sudo().sample_id, env[MODEL_SAMPLE_TEST])
        by_sample[test.sudo().sample_id] |= test
    same = {sample: found for sample, found in by_sample.items() if lookup.code_key(sample.code) == written}
    if same:
        return same
    return {
        sample: found
        for sample, found in by_sample.items()
        if len(written) >= 3 and lookup.code_key(sample.code).endswith(written)
    }


def plain(text):
    """A name without its punctuation, so Chì (Pb) is read as its words."""
    return PUNCTUATION.sub(" ", text or "")


def parameter_matches(tests, text):
    """The tests whose parameter the text may name, closest first, and the one it names clearly, or None."""
    read = lookup.readings(plain(text))
    found = []
    for test in tests:
        parameter = test.parameter_id
        value = lookup.score(plain(text), read, parameter.code, plain(parameter.name))
        if value >= SUGGEST_SCORE:
            found.append((value, test))
    found.sort(key=lambda pair: -pair[0])
    return lookup.chosen(found), [test for _value, test in lookup.closest(found)]


def parameter_question(env, code, text, tests, alike):
    """The question of which test of the sample a parameter means: the tests alike, else all of them when they are
    few, else the parameter's name."""
    offered = alike or (tests if len(tests) <= SUGGESTIONS else [])
    if len(offered) == 1:
        return question(QUESTION_YES_NO, env._("Did you mean %s?", offered[0].display_name), records=offered)
    if offered:
        return question(
            QUESTION_RECORDS,
            env._("Which test of %(code)s do you mean by %(text)s?", code=code, text=text),
            records=offered[:SUGGESTIONS],
        )
    return question(
        QUESTION_VALUE,
        env._(
            "%(code)s has no test named %(text)s. It has: %(names)s. Which one do you mean?",
            code=code,
            text=text,
            names=", ".join(tests.parameter_id.mapped("display_name")),
        ),
        placeholder=env._("The parameter's name"),
    )


def for_purpose(env, sample, tests, purpose):
    """The sample's tests the person may act on for the purpose, so no question offers a test they may not take."""
    if not purpose:
        return tests
    if purpose not in PURPOSES:
        raise OperationRefused(
            env._("The argument %(name)s must be one of %(values)s.", name="purpose", values=", ".join(PURPOSES))
        )
    kept = tests.filtered(PURPOSES[purpose])
    if not kept:
        if purpose == "claim":
            raise OperationRefused(env._("No test of %s waits for you to claim it.", sample.code))
        raise OperationRefused(env._("No test of %s is yours.", sample.code))
    return kept


@assistant_operation(
    "sample_test.find",
    "Find sample tests by the lab code of their sample and the names of their parameters, as the person wrote them, "
    "before entering or changing their results. Without parameters, answers every test of the sample. When the code "
    "or a parameter does not name one test clearly, MediLab asks the person which they mean and the turn ends.",
    {
        "type": "object",
        "properties": {
            "lab_code": {"type": "string", "description": "The sample's lab code as the person wrote it"},
            "parameters": {
                "type": "array",
                "items": {"type": "string"},
                "description": "The parameters' names as the person wrote them",
            },
            "purpose": {
                "type": "string",
                "enum": list(PURPOSES),
                "description": "claim: only the tests the person may claim; own: only the person's own tests, to "
                "start, finish or enter a result. Leave it out to read every test of the sample",
            },
        },
        "required": ["lab_code"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Finding sample tests"),
    done_label=_lt("Found sample tests"),
    records=lambda env, arguments, data: [
        listed(env, MODEL_SAMPLE_TEST, data.get("tests")),
        *question_records(env, data),
    ],
    category=CATEGORY,
)
def find_sample_tests(env, arguments):
    lab_code = arguments["lab_code"]
    samples = samples_by_code(env, lab_code)
    if len(samples) != 1:
        if samples:
            asking = question(
                QUESTION_RECORDS,
                env._("Several samples have a lab code ending in %s. Which one do you mean?", lab_code),
                records=list(samples)[:SUGGESTIONS],
            )
        else:
            asking = question(
                QUESTION_VALUE,
                env._("I couldn't find sample %s among the tests you may read. Which lab code do you mean?", lab_code),
                placeholder=env._("Lab code"),
            )
        return asked(asking, text=lab_code, tests=[])
    ((sample, tests),) = samples.items()
    tests = for_purpose(env, sample, tests, arguments.get("purpose"))
    if not arguments.get("parameters"):
        return {"note": FOUND_NOTE, "code": sample.code, "tests": [test_row(test) for test in most_pressing(tests)]}
    found = env[MODEL_SAMPLE_TEST]
    for text in arguments["parameters"]:
        meant, alike = parameter_matches(tests, text)
        if not meant:
            asking = parameter_question(env, sample.code, text, tests, alike)
            return asked(asking, text=text, code=sample.code, tests=[test_row(test) for test in found])
        found |= meant
    return {"note": FOUND_NOTE, "code": sample.code, "tests": [test_row(test) for test in found]}
