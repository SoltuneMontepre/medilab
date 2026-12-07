"""The assistant's changes a planner makes to a sample test and to a tester's hours, each through the dialog or the
form the planning board opens for it: marking a test urgent, changing or clearing its internal due date, and planned
OverTime. The due date is checked by the scheduler, whose refusal is given as it is."""

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.operations.planning import due_date_of
from odoo.addons.sol_assistant.operations.sample_tests import local_utc
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts.summaries import with_warnings
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import change, fields_summary
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_OVERTIME,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TEST_DUE_DATE_CHANGE,
    MODEL_SAMPLE_TEST_URGENT_MARK,
)

CATEGORY = "planning"

_lt = LazyTranslate(__name__)

TEST_ARGUMENT = {"type": "integer", "description": "The sample test's id, from planning.queue or sample_test.find"}
TEST_ARGUMENTS = {
    "type": "object",
    "properties": {"sample_test_id": TEST_ARGUMENT},
    "required": ["sample_test_id"],
    "additionalProperties": False,
}


def test_of(env, arguments):
    return find_readable(env, MODEL_SAMPLE_TEST, arguments["sample_test_id"])


def the_test(env, arguments, data):
    return [env[MODEL_SAMPLE_TEST].browse(data["id"])]


def test_answer(test):
    """The sample test's priority and due date after a change."""
    return {
        "id": test.id,
        "name": test.display_name,
        "priority": test.priority or "normal",
        "urgent_reason": test.urgent_reason or "",
        "due": utc_time(test.due_date),
        "at_risk": test.at_risk,
    }


def markable(env, arguments, marked):
    """The test the person may mark urgent, which is or is not marked now."""
    test = test_of(env, arguments)
    if not test.can_mark_urgent:
        raise OperationRefused(
            env._("Only its tester, the head of its department or the Lab Head marks %s urgent.", test.display_name)
        )
    if bool(test.marked_urgent) != marked:
        if marked:
            raise OperationRefused(env._("%s is not marked urgent.", test.display_name))
        raise OperationRefused(env._("%s is already marked urgent.", test.display_name))
    return test


def urgent_summary(env, arguments):
    test = markable(env, arguments, marked=False)
    if not arguments["reason"].strip():
        raise OperationRefused(env._("Ask the person why the test is urgent."))
    return fields_summary(
        test,
        [change(env._("Urgent"), env._("No"), env._("Yes")), change(env._("Reason"), "", arguments["reason"])],
    )


@assistant_operation(
    "sample_test.mark_urgent",
    "Mark an open sample test urgent with a reason, as its tester, the head of its department or the Lab Head: the "
    "plan then places it before the other work, which may propose a plan revision.",
    {
        "type": "object",
        "properties": {
            "sample_test_id": TEST_ARGUMENT,
            "reason": {"type": "string", "description": "Why it is urgent"},
        },
        "required": ["sample_test_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=urgent_summary,
    label=_lt("Marking a test urgent"),
    done_label=_lt("Marked a test urgent"),
    records=the_test,
    confirmation=lambda env, arguments, data: env._(
        "%s is marked urgent.", env[MODEL_SAMPLE_TEST].browse(data["id"]).display_name
    ),
)
def mark_urgent(env, arguments):
    test = markable(env, arguments, marked=False)
    env[MODEL_SAMPLE_TEST_URGENT_MARK].create({"sample_test_id": test.id, "reason": arguments["reason"]}).action_mark()
    return localized(env, test_answer(test))


@assistant_operation(
    "sample_test.unmark_urgent",
    "Take the urgent mark off a sample test someone marked urgent by hand. A test of an accepted priority order "
    "stays urgent.",
    TEST_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=lambda env, arguments: fields_summary(
        markable(env, arguments, marked=True),
        [
            change(env._("Urgent"), env._("Yes"), env._("No")),
            change(env._("Reason"), test_of(env, arguments).urgent_reason, ""),
        ],
    ),
    label=_lt("Removing an urgent mark"),
    done_label=_lt("Removed an urgent mark"),
    records=the_test,
    confirmation=lambda env, arguments, data: env._(
        "%s is no longer marked urgent.", env[MODEL_SAMPLE_TEST].browse(data["id"]).display_name
    ),
)
def unmark_urgent(env, arguments):
    test = markable(env, arguments, marked=True)
    test.action_unmark_urgent()
    return localized(env, test_answer(test))


def due_date_head(env, arguments):
    """The test whose internal due date the person changes: the head of its department or the Lab Head."""
    test = test_of(env, arguments)
    if not test.can_change_due_date:
        raise OperationRefused(
            env._(
                "Only the head of the department testing %s, or the Lab Head, changes its due date, while it waits "
                "or is tested.",
                test.display_name,
            )
        )
    return test


def new_due_date(env, arguments):
    """The test, the new due date and what the scheduler's check finds for it. A date the laboratory cannot meet is
    refused in the scheduler's words unless the person keeps it at risk."""
    test = due_date_head(env, arguments)
    if not arguments["reason"].strip():
        raise OperationRefused(env._("Ask the person why the due date changes."))
    due = due_date_of(env, test, arguments["date"])
    check = test._check_due_date(due)
    if not check.feasible and not arguments.get("keep_at_risk"):
        # sudo: the dialog words its refusal with the names of the department's bookings, as its head reads them.
        raise OperationRefused(test.sudo()._unmet_message(check))
    return test, due, check


def due_date_summary(env, arguments):
    test, due, check = new_due_date(env, arguments)
    # sudo: as above, why the date cannot be met and the bookings that would move are worded as the dialog words them.
    found = test.sudo()._due_date_check_text(check) or env._("A free slot ends by this date.")
    summary = fields_summary(
        test,
        [
            change(
                env._("Internal due date"), test.due_date and spoken_time(env, test.due_date), spoken_time(env, due)
            ),
            change(env._("Reason"), "", arguments["reason"]),
            change(env._("Check"), "", found),
        ],
    )
    text = env._("The laboratory cannot meet this date; the test is kept at risk and nothing is reserved for it.")
    return with_warnings(summary, [] if check.feasible else [{"text": text, "acknowledge": True}])


def due_date_changed(env, arguments, data):
    test = env[MODEL_SAMPLE_TEST].browse(data["id"])
    return env._("%(test)s is now due %(when)s.", test=test.display_name, when=spoken_time(env, test.due_date))


@assistant_operation(
    "sample_test.change_due_date",
    "Change the internal due date of a sample test with a reason, as the head of its department or the Lab Head. "
    "MediLab checks the date first: one the laboratory cannot meet is refused with why and the earliest feasible "
    "date, unless the person says to keep it at risk, which flags the test at risk.",
    {
        "type": "object",
        "properties": {
            "sample_test_id": TEST_ARGUMENT,
            "date": {
                "type": "string",
                "description": "YYYY-MM-DD for the end of that day, or YYYY-MM-DD HH:MM in the person's time zone",
            },
            "reason": {"type": "string", "description": "Why the due date changes"},
            "keep_at_risk": {
                "type": "boolean",
                "description": "True only when the person said to keep a date the laboratory cannot meet",
            },
        },
        "required": ["sample_test_id", "date", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=due_date_summary,
    label=_lt("Changing a due date"),
    done_label=_lt("Changed a due date"),
    records=the_test,
    confirmation=due_date_changed,
)
def change_due_date(env, arguments):
    test, due, check = new_due_date(env, arguments)
    dialog = env[MODEL_SAMPLE_TEST_DUE_DATE_CHANGE].create(
        {"sample_test_id": test.id, "due_date": due, "reason": arguments["reason"]}
    )
    if check.feasible:
        dialog.action_change()
    else:
        dialog.action_keep_at_risk()
    return localized(env, test_answer(test))


def changed_due_date(env, arguments):
    test = due_date_head(env, arguments)
    if not test.due_date_reason:
        raise OperationRefused(env._("The due date of %s was not changed by hand.", test.display_name))
    return test


@assistant_operation(
    "sample_test.clear_due_date",
    "Put back the automatic internal due date of a sample test whose due date was changed by hand: MediLab works "
    "it out again from the expected return date and the safety margin.",
    TEST_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=lambda env, arguments: fields_summary(
        changed_due_date(env, arguments),
        [
            change(
                env._("Internal due date"),
                spoken_time(env, test_of(env, arguments).due_date),
                env._("Automatic, from the expected return date"),
            ),
            change(env._("Reason"), test_of(env, arguments).due_date_reason, ""),
        ],
    ),
    label=_lt("Clearing a due date"),
    done_label=_lt("Cleared a due date"),
    records=the_test,
    confirmation=due_date_changed,
)
def clear_due_date(env, arguments):
    test = changed_due_date(env, arguments)
    env[MODEL_SAMPLE_TEST_DUE_DATE_CHANGE].create(
        {"sample_test_id": test.id, "due_date": test.due_date, "use_automatic": True}
    ).action_use_automatic()
    return localized(env, test_answer(test))


def overtime_values(overtime):
    """Planned OverTime as its list shows it."""
    return {
        "id": overtime.id,
        "tester": overtime.person_id.name,
        "department": overtime.department_id.name or "",
        "start": utc_time(overtime.starts_at),
        "end": utc_time(overtime.ends_at),
        "reason": overtime.reason or "",
    }


@assistant_operation(
    "overtime.list",
    "The planned OverTime the person may read that has not ended, of one tester or of all: the tester, the interval "
    "and the reason. Returns at most 50 with the count of all.",
    {
        "type": "object",
        "properties": {"person_id": {"type": "integer", "description": "Only this tester, from record.find"}},
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading planned OverTime"),
    done_label=_lt("Read planned OverTime"),
    records=lambda env, arguments, data: [listed(env, MODEL_OVERTIME, data["overtime"])],
)
def list_overtime(env, arguments):
    overtimes = env[MODEL_OVERTIME]
    domain = [("ends_at", ">=", fields.Datetime.now())]
    if "person_id" in arguments:
        domain.append(("person_id", "=", arguments["person_id"]))
    found = overtimes.search(domain, order="starts_at, id", limit=LIST_LIMIT)
    return localized(
        env, {"count": overtimes.search_count(domain), "overtime": [overtime_values(item) for item in found]}
    )


def overtime_interval(env, arguments, overtime=None):
    """The start and the end the change gives, in UTC; those the OverTime has for what is left out."""
    start = local_utc(env, arguments["start"], env._("The start")) if "start" in arguments else overtime.starts_at
    end = local_utc(env, arguments["end"], env._("The end")) if "end" in arguments else overtime.ends_at
    return start, end


def new_overtime(env, arguments):
    """The values of the OverTime to record, for a tester the person may read."""
    if not env[MODEL_OVERTIME]._has_permission("create"):
        raise OperationRefused(env._("You may not record OverTime."))
    person = find_readable(env, MODEL_PERSON, arguments["person_id"])
    if not arguments["reason"].strip():
        raise OperationRefused(env._("Ask the person why the OverTime is planned."))
    start, end = overtime_interval(env, arguments)
    return person, {"person_id": person.id, "starts_at": start, "ends_at": end, "reason": arguments["reason"]}


def record_summary(env, arguments):
    person, values = new_overtime(env, arguments)
    return fields_summary(
        env[MODEL_OVERTIME],
        [
            change(env._("OverTime for"), "", person.name),
            change(env._("Start"), "", spoken_time(env, values["starts_at"])),
            change(env._("End"), "", spoken_time(env, values["ends_at"])),
            change(env._("Reason"), "", values["reason"]),
        ],
    )


def overtime_kept(env, arguments, data):
    overtime = env[MODEL_OVERTIME].browse(data["id"])
    return env._(
        "OverTime is planned for %(person)s from %(start)s to %(end)s.",
        person=overtime.person_id.name,
        start=spoken_time(env, overtime.starts_at),
        end=spoken_time(env, overtime.ends_at),
    )


def the_overtime(env, arguments, data):
    overtime = env[MODEL_OVERTIME].browse(data["id"])
    return [overtime, overtime.person_id]


@assistant_operation(
    "overtime.record",
    "Record planned OverTime for a tester, an interval outside their working hours and a reason, so they can be "
    "booked in it; the plan of their department is worked out again. Only for a person who may record OverTime.",
    {
        "type": "object",
        "properties": {
            "person_id": {"type": "integer", "description": "The tester's id, from record.find of a person"},
            "start": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
            "end": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
            "reason": {"type": "string", "description": "Why the OverTime is planned"},
        },
        "required": ["person_id", "start", "end", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=record_summary,
    label=_lt("Recording OverTime"),
    done_label=_lt("Recorded OverTime"),
    records=the_overtime,
    confirmation=overtime_kept,
)
def record_overtime(env, arguments):
    _person, values = new_overtime(env, arguments)
    return localized(env, overtime_values(env[MODEL_OVERTIME].create(values)))


def overtime_change(env, arguments):
    """The OverTime and the values the change writes on it."""
    overtime = find_readable(env, MODEL_OVERTIME, arguments["overtime_id"])
    overtime.check_access("write")
    start, end = overtime_interval(env, arguments, overtime)
    values = {"starts_at": start, "ends_at": end}
    if "reason" in arguments:
        values["reason"] = arguments["reason"]
    values = {name: value for name, value in values.items() if value != overtime[name]}
    if not values:
        raise OperationRefused(env._("Say what to change: the OverTime's start, its end or its reason."))
    return overtime, values


def change_summary(env, arguments):
    overtime, values = overtime_change(env, arguments)
    return fields_summary(
        overtime,
        [
            "starts_at" in values
            and change(env._("Start"), spoken_time(env, overtime.starts_at), spoken_time(env, values["starts_at"])),
            "ends_at" in values
            and change(env._("End"), spoken_time(env, overtime.ends_at), spoken_time(env, values["ends_at"])),
            "reason" in values and change(env._("Reason"), overtime.reason, values["reason"]),
        ],
    )


@assistant_operation(
    "overtime.change",
    "Change the start, the end or the reason of planned OverTime the person may edit, found with overtime.list; the "
    "plan of the tester's department is worked out again.",
    {
        "type": "object",
        "properties": {
            "overtime_id": {"type": "integer", "description": "The OverTime's id, from overtime.list"},
            "start": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
            "end": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
            "reason": {"type": "string"},
        },
        "required": ["overtime_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=change_summary,
    label=_lt("Changing OverTime"),
    done_label=_lt("Changed OverTime"),
    records=the_overtime,
    confirmation=overtime_kept,
)
def change_overtime(env, arguments):
    overtime, values = overtime_change(env, arguments)
    overtime.write(values)
    return localized(env, overtime_values(overtime))
