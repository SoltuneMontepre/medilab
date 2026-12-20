"""The assistant's changes at the bench: claiming a sample test, starting and finishing its measurement, entering or
changing its draft result and sending it for approval, through the methods of the sample test's buttons, the result
form and Medilab Mobile's result routes. A result is taken exactly as the person wrote it and always shown first."""

import re

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_SIGN, TIER_WRITE
from odoo.addons.sol_assistant.operations.sample_tests import (
    CATEGORY,
    local_utc,
    me,
    own_booking,
    test_detail,
    test_of,
)
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.lookup import fold
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.summaries import (
    LINE_ADDED,
    LINE_CHANGED,
    change,
    fields_summary,
    line,
    selection_label,
    warning,
)
from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE, STATE_REJECTED, STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.results import (
    KIND_BELOW_LOQ,
    KIND_NOT_DETECTED,
    NATURE_DESCRIPTIVE,
    QUANTITATIVE_KINDS,
)

# A number as a result form takes it: digits with one decimal comma or point, and a sign.
NUMBER = re.compile(r"[+-]?\d+(?:[.,]\d+)?")
CONCLUSIONS = ("pass", "fail", "insufficient")
ENTRY_PROPERTIES = {
    "sample_test_id": {"type": "integer", "description": "The sample test's id, from sample_test.find"},
    "value": {
        "type": "string",
        "description": "The measured number exactly as the person wrote it, with its decimal comma or point",
    },
    "unit": {"type": "string", "description": "The unit as the person wrote it, when they gave one"},
    "text": {
        "type": "string",
        "description": "The description of a result of a descriptive way of testing, such as Colourless, as the person "
        "wrote it; empty to clear it. A number is never given as a text",
    },
    "kind": {
        "type": "string",
        "enum": list(QUANTITATIVE_KINDS),
        "description": "How a result of a quantitative way is reported, only when the person says so: measured, "
        "below_loq or not_detected. Left out, the kind follows the value and the way's LOD and LOQ; the printed text, "
        "such as < 3 mg/L or ND, is always written by the system",
    },
    "conclusion": {"type": "string", "enum": list(CONCLUSIONS), "description": "Against the regulation"},
    "measured_from": {
        "type": "string",
        "description": "When the measurement started, YYYY-MM-DD HH:MM in the person's time zone",
    },
}
TEST_ARGUMENTS = {
    "type": "object",
    "properties": {"sample_test_id": {"type": "integer", "description": "The sample test's id"}},
    "required": ["sample_test_id"],
    "additionalProperties": False,
}

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    (MODEL_PARAMETER_AUTHORIZATION, "_check_authorized"),
    *(
        (MODEL_SAMPLE_TEST, name)
        for name in (
            "_may_enter_from_phone",
            "_reported_result",
            "_result_refusal",
            "_testing_task",
            "action_claim_testing_task",
            "is_mine",
            "parameter_id",
            "way_id",
        )
    ),
    *(
        (MODEL_TEST_RESULT, name)
        for name in (
            "_check_entered",
            "_check_signable",
            "_check_warnings",
            "_entry_missing_message",
            "_is_entered",
            "_mobile_actions",
            "_mobile_detail",
            "_mobile_value",
            "_outside_limits",
            "_shown_value",
            "comparison_requested",
            "conclusion",
            "interruption_assessment",
            "is_interrupted",
            "limit_missing",
            "sample_test_id",
            "result_kind",
            "result_nature",
            "status",
            "value_display",
            "value_text",
        )
    ),
]


def the_test(env, arguments, data):
    """The sample test a change answers."""
    return [env[MODEL_SAMPLE_TEST].browse(data["id"])]


def changed_test(env, data):
    return env[MODEL_SAMPLE_TEST].browse(data["id"])


def claim_refusal(env, test):
    """Why the person may not claim the test's testing task, checked as claiming it checks, so no card offers it."""
    task = test._testing_task()
    if not task:
        return env._("%s has no testing task to claim.", test.display_name)
    if test.is_mine:
        return env._("%s is already yours.", test.display_name)
    if task.sudo().assignee_id or task.sudo().status != "open":
        return env._("%s is already claimed.", test.display_name)
    env[MODEL_PARAMETER_AUTHORIZATION]._check_authorized(me(env), test.parameter_id)
    return env._("%s waits in a queue you do not belong to.", test.display_name)


def claim_summary(env, arguments):
    test = test_of(env, arguments["sample_test_id"])
    if not test.can_claim:
        raise OperationRefused(claim_refusal(env, test))
    return fields_summary(test, [change(env._("Tester"), test.tester_id.name, me(env).name)])


@assistant_operation(
    "sample_test.claim",
    "Claim the testing task of a sample test of the person's department, so its test becomes theirs and they may "
    "enter its result.",
    TEST_ARGUMENTS,
    TIER_WRITE,
    summary=claim_summary,
    label=_lt("Claiming a sample test"),
    done_label=_lt("Claimed a sample test"),
    records=the_test,
    confirmation=lambda env, arguments, data: env._("%s is now yours.", changed_test(env, data).display_name),
    category=CATEGORY,
)
def claim_sample_test(env, arguments):
    test = test_of(env, arguments["sample_test_id"])
    test.action_claim_testing_task()
    return test_detail(test)


def booking_to(env, arguments, status):
    """The person's booking of the test in that status, which starting or finishing the measurement changes."""
    test = test_of(env, arguments["sample_test_id"])
    booking = own_booking(env, test, status)
    if booking:
        return test, booking
    if status == "scheduled":
        raise OperationRefused(
            env._("%s has no scheduled booking of yours to start; entering its result starts it.", test.display_name)
        )
    raise OperationRefused(env._("%s has no measurement of yours in progress.", test.display_name))


def booking_change(env, arguments, before, after):
    test, booking = booking_to(env, arguments, before)
    return fields_summary(
        test,
        [
            change(env._("Machine"), "", booking.sudo().machine_id.display_name),
            change(
                env._("Booking"),
                selection_label(booking, "status", before),
                selection_label(booking, "status", after),
            ),
        ],
    )


@assistant_operation(
    "sample_test.start",
    "Start the measurement of one of the person's sample tests: its scheduled booking, which starts the test.",
    TEST_ARGUMENTS,
    TIER_WRITE,
    summary=lambda env, arguments: booking_change(env, arguments, "scheduled", "in_progress"),
    label=_lt("Starting a measurement"),
    done_label=_lt("Started a measurement"),
    records=the_test,
    confirmation=lambda env, arguments, data: env._(
        "The measurement of %s started.", changed_test(env, data).display_name
    ),
    category=CATEGORY,
)
def start_sample_test(env, arguments):
    test, booking = booking_to(env, arguments, "scheduled")
    booking.action_start()
    return test_detail(test)


@assistant_operation(
    "sample_test.finish",
    "Mark the measurement of one of the person's sample tests finished, which frees its machine before the booking's "
    "end; the result is sent for approval apart.",
    TEST_ARGUMENTS,
    TIER_WRITE,
    summary=lambda env, arguments: booking_change(env, arguments, "in_progress", "done"),
    label=_lt("Finishing a measurement"),
    done_label=_lt("Finished a measurement"),
    records=the_test,
    confirmation=lambda env, arguments, data: env._(
        "The measurement of %s is finished and its machine is free.", changed_test(env, data).display_name
    ),
    category=CATEGORY,
)
def finish_sample_test(env, arguments):
    test, booking = booking_to(env, arguments, "in_progress")
    booking.action_done()
    return test_detail(test)


def checked_entries(env, arguments):
    """The entries of one call, each checked as the schema of a call is: one sample, and no test twice."""
    entries = arguments["entries"]
    if not entries:
        raise OperationRefused(env._("Give at least one result."))
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("sample_test_id"), int):
            raise OperationRefused(env._("Each result names its sample test."))
        unknown = [name for name in entry if name not in ENTRY_PROPERTIES]
        if unknown:
            raise OperationRefused(env._("Unknown arguments: %s.", ", ".join(unknown)))
        for name, value in entry.items():
            kind = bool if ENTRY_PROPERTIES[name]["type"] == "boolean" else str
            if name != "sample_test_id" and not isinstance(value, kind):
                raise OperationRefused(
                    env._("The argument %(name)s must be a %(type)s.", name=name, type=ENTRY_PROPERTIES[name]["type"])
                )
        for name, allowed in (("conclusion", CONCLUSIONS), ("kind", QUANTITATIVE_KINDS)):
            if entry.get(name) and entry[name] not in allowed:
                raise OperationRefused(
                    env._("The argument %(name)s must be one of %(values)s.", name=name, values=", ".join(allowed))
                )
        if entry["sample_test_id"] < 1 or entry["sample_test_id"] in seen:
            raise OperationRefused(env._("Give each sample test once, by an id from sample_test.find."))
        seen.add(entry["sample_test_id"])
    tests = [test_of(env, entry["sample_test_id"]) for entry in entries]
    if len({test.sudo().sample_id for test in tests}) > 1:
        raise OperationRefused(env._("Enter the results of one sample at a time."))
    return list(zip(entries, tests, strict=True))


def number_of(env, written):
    """The number as written, with the decimals typed: one decimal comma or point, never a thousands separator."""
    if not NUMBER.fullmatch(written.strip()):
        raise OperationRefused(
            env._(
                "%s is not one number as the result form takes it: one decimal comma or point and no thousands "
                "separator. Ask the person to write it again.",
                written,
            )
        )
    number = written.strip().replace(",", ".")
    return float(number), len(number.partition(".")[2])


def draft_of(env, test):
    """The draft reported result of the test, which an entry changes, or none, when an entry enters a new result."""
    reported = test._reported_result()
    if reported and reported.status == STATE_NONE:
        if not reported._mobile_actions()["edit"]:
            raise OperationRefused(env._("You may not change the draft result of %s.", test.display_name))
        return reported
    if not test._may_enter_from_phone(reported):
        raise OperationRefused(
            test._result_refusal() or env._("No result can be entered for %s now.", test.display_name)
        )
    return env[MODEL_TEST_RESULT]


def entry_values(env, entry, test, draft):
    """The fields of the result an entry sets, as the result form sets them, after checking the unit written."""
    values = {}
    if "value" in entry:
        values["value"], values["value_decimals"] = number_of(env, entry["value"])
    if "text" in entry:
        values["value_text"] = entry["text"].strip() or False
    if "kind" in entry:
        values["result_kind"] = entry["kind"]
    if "conclusion" in entry:
        values["conclusion"] = entry["conclusion"]
    if "measured_from" in entry:
        values["started_at"] = local_utc(env, entry["measured_from"], env._("When the measurement started"))
    if not values:
        raise OperationRefused(
            env._("Give the result of %s as a number, below the LOQ, not detected or a description.", test.display_name)
        )
    check_nature(env, entry, test, draft)
    unit = draft.sudo().unit_id.name if draft else test._mobile_detail()["unit"]
    if entry.get("unit") and unit and fold(entry["unit"]) != fold(unit):
        raise OperationRefused(
            env._(
                "%(test)s is entered in %(unit)s, not %(written)s. Ask the person for the value in %(unit)s.",
                test=test.display_name,
                unit=unit,
                written=entry["unit"],
            )
        )
    return values


def check_nature(env, entry, test, draft):
    """Refuse a description for a way of testing that gives numbers, and a number or a kind for one that gives
    descriptions, also when a draft already holds a result."""
    nature = draft.result_nature if draft else test.sudo().way_id.result_nature
    if nature == NATURE_DESCRIPTIVE:
        if "value" in entry or "kind" in entry:
            raise OperationRefused(
                env._("%s gives descriptive results: give the description as the person wrote it.", test.display_name)
            )
    elif "text" in entry:
        raise OperationRefused(
            env._(
                "%s gives numbers: give the value as written, or below_loq or not_detected, never a text.",
                test.display_name,
            )
        )


def previewed(env, test, draft, values):
    """The result as the form would hold it with the values, worked out without saving anything."""
    if draft:
        return draft.new(values, origin=draft)
    return env[MODEL_TEST_RESULT].new({"sample_test_id": test.id, **values})


def check_conclusion(env, result, test):
    """Refuse a conclusion the result form would refuse on saving, before any card offers it."""
    if not result.comparison_requested:
        raise OperationRefused(
            env._(
                "%s is outside the requested regulation comparison, so it takes no conclusion. Enter it without one.",
                test.display_name,
            )
        )
    if result.limit_missing and result.conclusion != "insufficient":
        raise OperationRefused(
            env._(
                "The regulation sets no limit for %s on the sample's type, so it can only be assessed as insufficient "
                "basis.",
                test.display_name,
            )
        )


def warnings_of(env, result, entry):
    """What the result form would warn about: the sanity check and a value outside the limit assessed as a pass, which
    the person acknowledges, and a missing limit and a value the system reports below the LOQ or not detected, which
    only inform."""
    found = [warning(text, True) for text in result._check_warnings()]
    if result.conclusion == "pass" and result._outside_limits():
        found.append(
            warning(env._("%s is outside the regulation limit, so it cannot pass.", result._shown_value()), True)
        )
    if result.comparison_requested and result.limit_missing:
        found.append(
            warning(env._("The regulation sets no limit for it on the sample's type: only insufficient basis."), False)
        )
    if "kind" not in entry and "value" in entry and result.result_kind in (KIND_BELOW_LOQ, KIND_NOT_DETECTED):
        found.append(
            warning(
                env._("The value is below a detection limit, so it is reported as %s.", result.value_display), False
            )
        )
    return found


def entry_card(env, entry, test):
    """What the card shows of one entry: whether it changes a draft, the result before and after with what was
    understood, and the warnings."""
    draft = draft_of(env, test)
    values = entry_values(env, entry, test, draft)
    result = previewed(env, test, draft, values)
    if entry.get("conclusion"):
        check_conclusion(env, result, test)
    if not result._is_entered():
        raise OperationRefused(result._entry_missing_message())
    shown = result._mobile_value()
    rejected = test._reported_result().filtered(lambda reported: reported.status == STATE_REJECTED)
    changes = [
        change(env._("Way of testing"), "", result.sudo().parameter_method_id.display_name),
        rejected and change(env._("Rejected result"), rejected._mobile_value(), ""),
        change(env._("Result"), draft._mobile_value() if draft else "", shown),
        "value" in entry
        and change(
            env._("As written"),
            "",
            env._("%(written)s, %(decimals)s decimals", written=entry["value"], decimals=values["value_decimals"]),
        ),
        result.comparison_requested and change(env._("Regulation limit"), "", result.limit_display),
        "conclusion" in entry
        and change(
            env._("Conclusion"),
            selection_label(draft, "conclusion", draft.conclusion) if draft else "",
            selection_label(result, "conclusion", entry["conclusion"]),
        ),
        "started_at" in values and change(env._("Measured from"), "", spoken_time(env, values["started_at"])),
    ]
    return bool(draft), [item for item in changes if item], warnings_of(env, result, entry)


def enter_summary(env, arguments):
    """One test's result as the record's changes; the tests of one sample as a line each, under the sample."""
    entries = checked_entries(env, arguments)
    if len(entries) == 1:
        test = entries[0][1]
        _changed, changes, warnings = entry_card(env, *entries[0])
        return {**fields_summary(test, changes), "warnings": warnings}
    lines = []
    warnings = []
    for entry, test in entries:
        changed, changes, found = entry_card(env, entry, test)
        name = test.parameter_id.display_name
        lines.append(line(LINE_CHANGED if changed else LINE_ADDED, name, changes))
        warnings += [{**item, "text": f"{name}: {item['text']}"} for item in found]
    sample = entries[0][1].sudo().sample_id.with_env(env)
    return {**fields_summary(sample, []), "lines": lines, "warnings": warnings}


def entered(env, arguments, data):
    """The results saved, as MediLab holds them now."""
    results = env[MODEL_TEST_RESULT].browse([result["id"] for result in data["results"]])
    shown = "; ".join(f"{result.sample_test_id.display_name}: {result._mobile_value()}" for result in results)
    return env._("Saved as a draft to send for approval: %s.", shown)


@assistant_operation(
    "result.enter",
    "Enter or change the draft results of one sample's tests, as the person gave them: each value exactly as written, "
    "or a text, with the conclusion and when the measurement started when they said so. Find the tests with "
    "sample_test.find first. A rejected result's retest is entered the same way. The person always confirms the card.",
    {
        "type": "object",
        "properties": {
            "entries": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": ENTRY_PROPERTIES,
                    "required": ["sample_test_id"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["entries"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=enter_summary,
    label=_lt("Entering results"),
    done_label=_lt("Entered results"),
    records=lambda env, arguments, data: [
        env[MODEL_TEST_RESULT].browse([result["id"] for result in data["results"]]),
        env[MODEL_SAMPLE_TEST].browse([result["sample_test_id"] for result in data["results"]]),
    ],
    confirmation=entered,
    category=CATEGORY,
)
def enter_results(env, arguments):
    results = env[MODEL_TEST_RESULT]
    for entry, test in checked_entries(env, arguments):
        draft = draft_of(env, test)
        values = entry_values(env, entry, test, draft)
        if draft:
            if values:
                draft.write(values)
            result = draft
        else:
            result = results.create({"sample_test_id": test.id, **values})
        result._check_entered(result)
        results |= result
    return {"results": [result._mobile_detail() for result in results]}


def draft_to_send(env, arguments):
    """The draft reported result of the test, checked as sending it checks it before the signing code is asked."""
    test = test_of(env, arguments["sample_test_id"])
    result = test._reported_result()
    if not result or result.status != STATE_NONE:
        raise OperationRefused(env._("%s has no draft result to send.", test.display_name))
    if not result._mobile_actions()["sign"]:
        raise OperationRefused(env._("You may not send the result of %s.", test.display_name))
    result._check_signable()
    if result.is_interrupted and result.interruption_assessment != "usable":
        raise OperationRefused(
            env._("An interrupted result is sent only once the head of department assesses it as usable.")
        )
    if result.conclusion == "pass" and result._outside_limits():
        raise OperationRefused(env._("%s is outside the regulation limit, so it cannot pass.", result._shown_value()))
    return test, result


def send_summary(env, arguments):
    test, result = draft_to_send(env, arguments)
    summary = fields_summary(
        result,
        [
            change(env._("Sample test"), "", test.display_name),
            change(env._("Result"), "", result._mobile_value()),
            result.conclusion
            and change(env._("Conclusion"), "", selection_label(result, "conclusion", result.conclusion)),
            change(
                env._("Status"),
                selection_label(result, "status", STATE_NONE),
                selection_label(result, "status", STATE_REQUESTED),
            ),
        ],
    )
    return {**summary, "warnings": [warning(text, True) for text in result._check_warnings()]}


def sent(env, arguments, data):
    result = env[MODEL_TEST_RESULT].browse(data["result"]["id"])
    if result.status == STATE_REQUESTED:
        return env._("The result of %s was sent for approval.", result.sample_test_id.display_name)
    return env._(
        "Sign the result of %s in its signing dialog to send it for approval.", result.sample_test_id.display_name
    )


@assistant_operation(
    "result.send",
    "Send the draft result of one of the person's sample tests for approval. It is signed: MediLab checks it and opens "
    "the result's signing dialog, where the person acknowledges its warnings and signs.",
    TEST_ARGUMENTS,
    TIER_SIGN,
    summary=send_summary,
    label=_lt("Sending a result"),
    done_label=_lt("Sent a result"),
    records=lambda env, arguments, data: [env[MODEL_TEST_RESULT].browse(data["result"]["id"])],
    confirmation=sent,
    category=CATEGORY,
)
def send_result(env, arguments):
    _test, result = draft_to_send(env, arguments)
    return {
        "sign": {"model": result._name, "id": result.id},
        "warnings": result._check_warnings(),
        "result": result._mobile_detail(),
    }
